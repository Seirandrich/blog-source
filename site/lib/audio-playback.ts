type AudioSource = Pick<HTMLAudioElement,
  'addEventListener' | 'removeEventListener' | 'play' | 'pause' | 'load' |
  'paused' | 'ended' | 'currentTime' | 'duration' | 'readyState' | 'error' | 'muted' | 'loop'>;

interface PlaybackOptions {
  onChange?: () => void;
  onPlay?: (source: AudioSource) => void;
}

// The same controller drives one song and a playlist; it never starts on creation.
export function createAudioPlayback(sources: AudioSource[], { onChange = () => {}, onPlay = () => {} }: PlaybackOptions = {}) {
  if (!sources.length) throw new Error('播放器至少需要一首音频。');
  const multiple = sources.length > 1;
  let index = 0;
  let repeat = false;
  let failed = false;
  let request = 0;
  const current = () => sources[index];

  async function play() {
    const source = current();
    const attempt = ++request;
    failed = false;
    if (source.error) source.load();
    if (source.ended) source.currentTime = 0;
    onChange();
    try { await source.play(); }
    catch (failure) {
      // A cancelled load or an earlier track must not overwrite the new state.
      if (attempt !== request || source !== current() || (failure instanceof Error && failure.name === 'AbortError')) return;
      failed = true;
      onChange();
    }
  }

  function pause() {
    request++;
    current().pause();
    onChange();
  }

  function stop() {
    pause();
    if (current().readyState > 0) current().currentTime = 0;
    failed = false;
    onChange();
  }

  function seek(seconds: number) {
    const source = current();
    if (Number.isFinite(seconds) && Number.isFinite(source.duration)) {
      source.currentTime = Math.max(0, Math.min(source.duration, seconds));
    }
    onChange();
  }

  function select(next: number, autoplay = true) {
    if (!Number.isInteger(next) || next < 0 || next >= sources.length) throw new RangeError('曲目编号无效。');
    if (next === index) return autoplay ? play() : undefined;
    const previous = current();
    request++;
    index = next;
    previous.pause();
    const source = current();
    source.pause();
    if (source.readyState > 0) source.currentTime = 0;
    failed = false;
    onChange();
    if (autoplay) return play();
  }

  function skip(direction: -1 | 1) {
    if (!multiple) { seek(current().currentTime + direction * 10); return; }
    const next = index + direction;
    if (!repeat && (next < 0 || next >= sources.length)) return;
    return select((next + sources.length) % sources.length, !current().paused);
  }

  function toggleRepeat() {
    repeat = !repeat;
    for (const source of sources) source.loop = !multiple && repeat;
    onChange();
  }

  function toggleMute() {
    const muted = !current().muted;
    for (const source of sources) source.muted = muted;
    onChange();
  }

  const listeners: Array<() => void> = [];
  for (const source of sources) {
    const listen = (event: string, callback: () => void) => {
      source.addEventListener(event, callback);
      listeners.push(() => source.removeEventListener(event, callback));
    };
    listen('play', () => {
      if (source !== current()) { source.pause(); return; }
      for (const other of sources) if (other !== source) other.pause();
      onPlay(source);
      onChange();
    });
    listen('ended', () => {
      if (source !== current()) return;
      if (multiple && (index + 1 < sources.length || repeat)) void select((index + 1) % sources.length);
      else onChange();
    });
    listen('error', () => {
      if (source !== current()) return;
      failed = true;
      onChange();
    });
    for (const event of ['playing', 'waiting', 'pause', 'timeupdate', 'loadedmetadata', 'durationchange', 'emptied', 'volumechange']) {
      listen(event, () => { if (source === current()) onChange(); });
    }
  }

  return {
    get index() { return index; },
    get repeat() { return repeat; },
    get failed() { return failed; },
    play, pause, stop, seek, select, skip, toggleRepeat, toggleMute,
    toggle() { return current().paused || current().ended ? play() : pause(); },
    destroy() {
      request++;
      for (const remove of listeners) remove();
      for (const source of sources) source.pause();
    },
  };
}
