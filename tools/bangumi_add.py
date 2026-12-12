"""Download Bangumi subject metadata and thumbnails by numeric subject ID."""

from bangumi_entities import main


if __name__ == "__main__":
    main(subjects_only=True)
