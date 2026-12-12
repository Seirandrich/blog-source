"""Import completed collections through authenticated API + public webpage dates.

Run from a terminal. The token is prompted once per run and never saved. Logs
and indices are outside this import. Private records stay in ignored local work.
"""

import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import re
import shutil

import bangumi
from bangumi_auth import ApiClient, ApiError, prompt_token, thumbnail_url
import bangumi_sync as sync


TYPE_IDS = {"book": 1, "anime": 2, "music": 3, "game": 4, "real": 6}


def collection_path(username, subject_type, offset):
    return f"/v0/users/{username}/collections?subject_type={TYPE_IDS[subject_type]}&type=2&limit=50&offset={offset}"


def validate_page(page, subject_type, offset):
    bangumi.require(isinstance(page, dict), "API 收藏分页", "响应不是对象")
    total, rows = page.get("total"), page.get("data")
    bangumi.require(type(total) is int and total >= 0, "API 收藏分页", "总数无效")
    bangumi.require(type(page.get("offset")) is int and page["offset"] == offset, "API 收藏分页", "分页偏移不符")
    bangumi.require(page.get("limit") == 50, "API 收藏分页", "分页大小不符")
    bangumi.require(isinstance(rows, list) and len(rows) <= 50 and offset + len(rows) <= total,
                    "API 收藏分页", "记录列表或分页数量不符")
    bangumi.require(bool(rows) or total == offset == 0, "API 收藏分页", "未到末尾却返回空页")
    for row in rows:
        bangumi.require(isinstance(row, dict), "API 收藏", "记录不是对象")
        key = row.get("subject_id")
        bangumi.require(type(key) is int and key > 0, "API 收藏", "作品编号无效")
        bangumi.require(type(row.get("subject_type")) is int and row["subject_type"] == TYPE_IDS[subject_type], "API 收藏", "作品类型不符")
        bangumi.require(type(row.get("type")) is int and row["type"] == 2, "API 收藏", "返回了非已完成收藏")
        bangumi.require(type(row.get("private")) is bool, "API 收藏", "缺少明确的私密标记")
        bangumi.require(type(row.get("rate")) is int and 0 <= row["rate"] <= 10, "API 收藏", "评分字段无效")
        bangumi.require(isinstance(row.get("tags"), list) and all(isinstance(tag, str) and tag for tag in row["tags"]), "API 收藏", "标签字段无效")
        bangumi.require(len(set(row["tags"])) == len(row["tags"]), "API 收藏", "标签重复")
        bangumi.require(row.get("comment") is None or isinstance(row["comment"], str), "API 收藏", "短评字段无效")
    return rows


def page_signature(page):
    # Global subject scores and popularity can change during our own crawl.
    # Compare the owner's collection fields, not unrelated people's activity.
    fields = ("subject_id", "subject_type", "type", "private", "rate", "tags", "comment")
    return {"total": page["total"], "data": [{field: row.get(field) for field in fields} for row in page["data"]]}


def read_api_collections(api, username, types, work, fresh):
    records, counts, pages = {}, {}, []
    for subject_type in types:
        offset, expected, first = 0, None, None
        while expected is None or offset < expected:
            path = collection_path(username, subject_type, offset)
            cache = work / "api" / f"{subject_type}-{offset}.json"
            cached = cache.is_file() and not fresh
            if cached:
                saved = bangumi.read_json(cache)
                bangumi.require(saved["path"] == path, "API 缓存", "账号或分页不符，请使用 --fresh")
                page = saved["response"]
            else:
                page = api.get(path)
                saved = {"path": path, "captured_at": sync.now(), "response": page}
            rows = validate_page(page, subject_type, offset)
            if expected is None:
                expected, first = page["total"], page
            bangumi.require(page["total"] == expected, "API 收藏分页", "总数发生变化，请使用 --fresh")
            for row in rows:
                key = row["subject_id"]
                bangumi.require(key not in records, "API 收藏分页", "作品编号重复，不能声明完整，请使用 --fresh")
                records[key] = row
            sync.write_json(cache, saved)
            pages.append({"path": path, "captured_at": saved["captured_at"], "count": len(rows)})
            offset += len(rows)
            print(f"API {subject_type}：{offset}/{expected}" + ("（读取缓存）" if cached else ""), flush=True)
        latest = api.get(collection_path(username, subject_type, 0))
        validate_page(latest, subject_type, 0)
        bangumi.require(page_signature(latest) == page_signature(first), "API 收藏分页", "采集期间首页记录变化，请使用 --fresh")
        counts[subject_type] = {"expected": expected, "collected": offset}
    return records, counts, pages


def save_private_records(records, directory):
    # This backup never goes into data/ or public import manifests. It retains
    # API updated_at as source data, not as an invented collection date.
    private = [row for row in records.values() if row["private"]]
    if private:
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        directory.chmod(0o700)
        target = directory / "collections.json"
        temporary = directory / "collections.json.part"
        try:
            descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
                json.dump({"schema_version": 1, "captured_at": sync.now(), "records": private}, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
            temporary.replace(target)
            target.chmod(0o600)
        finally:
            temporary.unlink(missing_ok=True)
        print(f"发现 {len(private)} 条私密收藏，已保存本地备份：{target}；公开数据不会包含它们。", flush=True)
    return len(private)


def merge_records(api, api_records, web_records, work, fresh, selected_ids=None):
    public = {key: row for key, row in api_records.items() if not row["private"]}
    bangumi.require(set(public) == set(web_records), "API／网页核对",
                    f"公开作品编号集合不一致（API {len(public)}、网页 {len(web_records)}）；没有写入正式库，请使用 --fresh 重试")
    if selected_ids is not None:
        public = {key: row for key, row in public.items() if key in selected_ids}
    records, missing = {}, {}
    differences = {field: 0 for field in ("rating", "tags", "comment")}
    for position, (key, row) in enumerate(public.items(), 1):
        record = deepcopy(web_records[key])
        bangumi.require(TYPE_IDS[record["subject"]["type"]] == row["subject_type"], "API／网页核对", "作品类型不一致")
        collection = {"rating": row["rate"] or None, "tags": row["tags"], "comment": row.get("comment") or ""}
        for field, value in collection.items():
            differences[field] += int(record["collection"][field] != value)
        record["collection"].update(collection)
        record["source"]["method"] = "api_with_collection_html_date"
        subject = row.get("subject")
        bangumi.require(subject is None or isinstance(subject, dict), "API 条目", "条目信息格式不符")
        if isinstance(subject, dict):
            bangumi.require(subject.get("id") == key and subject.get("type") == row["subject_type"], "API 条目", "作品编号或类型不符")
            for field in ("name", "name_cn"):
                if isinstance(subject.get(field), str) and (field == "name_cn" or subject[field]):
                    record["subject"][field] = subject[field]
        image_url = thumbnail_url(subject or {}) or record["subject"]["cover"]["source_url"]
        if not image_url:
            cache = work / "subjects" / f"{key}.json"
            try:
                if cache.is_file() and not fresh:
                    detail = bangumi.read_json(cache)
                else:
                    detail = api.get(f"/v0/subjects/{key}")
                bangumi.require(detail.get("id") == key, "API 条目", "补充条目的编号不符")
                image_url = thumbnail_url(detail)
                # Do not cache empty covers: another run should retry them.
                if image_url:
                    sync.write_json(cache, {"id": key, "images": {"common": image_url}})
                else:
                    missing[str(key)] = {"reason": "api_no_cover"}
            except ApiError as error:
                if error.status not in {403, 404}:
                    raise
                missing[str(key)] = {"reason": "api_cover_unavailable", "detail": str(error)}
        record["subject"]["cover"] = {"source_url": image_url, "local_path": None}
        records[key] = record
        if position % 20 == 0 or position == len(public):
            print(f"作品与封面地址核对：{position}/{len(public)}", flush=True)
    return records, missing, differences


def load_snapshot(api, private_dir, username, types, work, fetcher, fresh, existing_ids=None):
    api_records, api_counts, api_pages = read_api_collections(api, username, types, work, fresh)
    private_count = save_private_records(api_records, private_dir)
    public = {key: row for key, row in api_records.items() if not row["private"]}
    selected_ids = set(public) if existing_ids is None else set(public) - existing_ids
    selected_types = {public[key]["subject_type"] for key in selected_ids}
    # A genuinely empty category may have no "completed" tab in its HTML.
    # In new-only mode, no webpage or subject detail is needed for old keys.
    web_types = [kind for kind in types if TYPE_IDS[kind] in selected_types]
    for kind in types:
        if kind not in web_types:
            reason = "没有新增 key" if existing_ids is not None else "没有公开已完成收藏"
            print(f"{kind}：{reason}（API 已核对），跳过网页抓取。", flush=True)
    web_records, _, counts, pages = sync.read_collection_pages(username, web_types, work, fetcher, fresh)
    compared = {key: row for key, row in public.items() if row["subject_type"] in selected_types}
    records, missing, differences = merge_records(api, compared, web_records, work, fresh, selected_ids)
    for subject_type in types:
        if subject_type not in counts:
            public_count = sum(row["subject_type"] == TYPE_IDS[subject_type] for row in public.values())
            reason = "no_new_subjects" if public_count else "api_empty_collection"
            counts[subject_type] = {"expected": public_count, "collected": 0, "web_skipped": reason}
        counts[subject_type]["api_total_including_private"] = api_counts[subject_type]["collected"]
    print(f"当前公开已完成收藏 {len(public)} 条；本次处理 {len(records)} 条。", flush=True)
    return records, missing, counts, pages, {
        "authenticated": True, "api_pages": api_pages, "private_records_excluded": private_count,
        "api_web_field_differences": differences,
        "private_backup_complete": private_count == 0,
        "remote_record_count": len(public), "skipped_existing_records": len(public) - len(selected_ids),
    }


def synchronize(api, username, types, work, data, reports, fetcher, fresh=False, *, private_dir, mode="update"):
    bangumi.require(mode in {"new", "update"}, "同步模式", "需要 new 或 update")
    identity = api.get("/v0/me")
    bangumi.require(identity.get("username") == username, "API 账号", f"Token 所属账号不是 {username}，已停止")
    print(f"账号验证通过：{username}", flush=True)
    work.mkdir(parents=True, exist_ok=True)
    work.chmod(0o700)
    state_path = work / "state.json"
    state = bangumi.read_json(state_path) if state_path.is_file() else {}
    same_run = state.get("complete") is False and state.get("mode", "update") == mode
    if state and not same_run:
        # A successful old run must not keep supplying stale collection pages.
        fresh = True
    if fresh:
        # Do not mix unvisited pages from an older run into a resumed fresh run.
        # The local private backup is deliberately outside these cache folders.
        for name in ("api", "pages", "subjects"):
            cache = work / name
            if cache.exists():
                shutil.rmtree(cache)
    existing_ids = None
    if mode == "new":
        if same_run and "existing_ids" in state:
            # Keep the original boundary: JSON written before an interrupted
            # image download must still be eligible for this run's resumption.
            keys = state["existing_ids"]
            bangumi.require(isinstance(keys, list) and all(type(key) is int and key > 0 for key in keys),
                            "新增同步断点", "已有 key 清单无效")
            existing_ids = set(keys)
        else:
            existing_ids = set()
            for path in data.glob("*.json"):
                record = bangumi.read_json(path)
                key = record.get("subject_id")
                bangumi.require(type(key) is int and key > 0 and path.name == f"{key}.json", path, "本地 key 或文件名无效")
                bangumi.require(record.get("collection", {}).get("username") == username, path, "本地收藏账号不符")
                existing_ids.add(key)
    state = {"complete": False, "started_at": sync.now(), "mode": mode}
    if existing_ids is not None:
        state["existing_ids"] = sorted(existing_ids)
    sync.write_json(state_path, state)
    report = sync.synchronize(username, types, work, data, reports, fetcher, fresh,
                              method="api_with_collection_html_date", mode=mode,
                              snapshot_loader=lambda *args: load_snapshot(api, private_dir, *args, existing_ids=existing_ids))
    state.update(complete=report["metadata_complete"] and report["media_complete"], finished_at=sync.now())
    sync.write_json(state_path, state)
    if report["private_records_excluded"]:
        print("私密收藏仅保存了本地 API 原始记录，日期、图片及持久备份位置仍待处理。", flush=True)
    return report


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--username", default="seiran")
    cli.add_argument("--types", nargs="+", choices=sync.TYPES, default=list(sync.TYPES))
    cli.add_argument("--mode", choices=["new", "update"], default="update",
                     help="new 只新增本地没有的 key；update 比较并更新所有当前已完成收藏（含新增）")
    cli.add_argument("--fresh", action="store_true", help="重新抓取所有分页；已有相同来源图片仍复用")
    args = cli.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]+", args.username) or len(set(args.types)) != len(args.types):
        cli.error("用户名或条目类型不合法")
    try:
        report = synchronize(ApiClient(prompt_token()), args.username, args.types,
                             bangumi.ROOT / f".work/bangumi-{args.mode}",
                             bangumi.ROOT / "data/bangumi", bangumi.ROOT / "data/imports/bangumi",
                             sync.Fetcher(), args.fresh, private_dir=bangumi.ROOT / ".local/bangumi", mode=args.mode)
    except KeyboardInterrupt:
        cli.exit(130, f"已停止；重新运行 make bangumi-{args.mode} 可续传。\n")
    except (RuntimeError, ValueError, OSError) as error:
        cli.exit(1, f"导入未完成：{error}\n已保存可用断点；请将错误信息发回，不要发送 Token。\n")
    if not report["media_complete"] or report["pending_thumbnails_total"] or report["private_records_excluded"]:
        cli.exit(2, "公开收藏文本已保存，仍有待处理项，详见上述清单。\n")
    print("本次同步完成，正式库仅保存 JSON 与缩略图；尚未提交 Git 或发布网站。")


if __name__ == "__main__":
    main()
