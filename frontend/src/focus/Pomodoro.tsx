import { useCallback, useEffect, useRef, useState } from "react";
import { focusClock, focusHistory, type FocusAction, type FocusClock, type FocusSession,
  type FocusSettings, type StudyHistory } from "../api";
import type { ActivePaper } from "./ActivePaper";
import "./pomodoro.css";

const phaseLabel = { idle: "Focus", focus: "Focus", short: "Short break", long: "Long break" };
const workspaceName = (name: string) => name === "board" ? "Canvas" : name[0].toUpperCase() + name.slice(1);
const title = (s: FocusSession) => s.title ?? (s.linked ? "Removed paper" : "General study");
const errorText = (e: unknown) => e instanceof Error ? e.message : "Timer unavailable";
const storageKey = "atlas.focus.position";
type Position = { x: number; y: number };

function duration(ms: number, clock = false) {
  const seconds = clock ? Math.ceil(ms / 1000) : Math.floor(ms / 1000);
  const minutes = Math.floor(seconds / 60);
  if (clock) return [minutes, seconds % 60].map(n => String(n).padStart(2, "0")).join(":");
  return minutes >= 60 ? `${Math.floor(minutes / 60)}h ${minutes % 60}m` : `${minutes}m ${seconds % 60}s`;
}

function position(): Position {
  try {
    const p = JSON.parse(localStorage.getItem(storageKey) ?? "null");
    if (p && p.x >= 0 && p.x <= 1 && p.y >= 0 && p.y <= 1) return p;
  } catch { /* Storage may be disabled. */ }
  return { x: 1, y: 1 };
}

export function Pomodoro({ paper, workspace }: { paper: ActivePaper | null; workspace: string }) {
  const [clock, setClock] = useState<FocusClock>();
  const [panel, setPanel] = useState<"mini" | "timer" | "history" | "settings">("mini");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [now, setNow] = useState(Date.now);
  const [pos, setPos] = useState(position);
  const drag = useRef<{ x: number; y: number } | null>(null);
  const offset = useRef(0);
  const channel = useRef<BroadcastChannel | null>(null);
  const serial = useRef(0);
  const lastRevision = useRef<number | undefined>(undefined);

  const sync = useCallback(async (command?: Parameters<typeof focusClock>[0]) => {
    const ticket = ++serial.current;
    if (command) setBusy(true);
    try {
      const next = await focusClock(command);
      if (command) channel.current?.postMessage(next.revision);
      if (ticket === serial.current) {
        offset.current = next.now - Date.now();
        setNow(next.now);
        if (lastRevision.current !== undefined && lastRevision.current !== next.revision)
          window.dispatchEvent(new Event("atlas-focus-change"));
        lastRevision.current = next.revision;
        setClock(next);
        setError("");
        if (command?.action === "settings") setPanel("timer");
      }
    } catch (e) {
      if (ticket === serial.current) {
        setError(errorText(e));
        if (command) {
          try {
            const latest = await focusClock();
            if (ticket === serial.current) {
              offset.current = latest.now - Date.now();
              setClock(latest); setNow(latest.now);
            }
          } catch { /* Keep the original error visible. */ }
        }
      }
    } finally { if (command) setBusy(false); }
  }, []);

  useEffect(() => {
    const refresh = () => { if (!document.hidden) void sync(); };
    const bus = typeof BroadcastChannel === "undefined" ? null : new BroadcastChannel("atlas.focus");
    channel.current = bus;
    if (bus) bus.onmessage = refresh;
    const poll = window.setInterval(refresh, 30000);
    document.addEventListener("visibilitychange", refresh);
    window.addEventListener("focus", refresh);
    void sync();
    return () => {
      bus?.close(); channel.current = null; clearInterval(poll);
      document.removeEventListener("visibilitychange", refresh);
      window.removeEventListener("focus", refresh);
    };
  }, [sync]);

  useEffect(() => {
    if (!clock?.deadline) return;
    const tick = window.setInterval(() => setNow(Date.now() + offset.current), 250);
    const expiry = window.setTimeout(() => void sync(), Math.max(0, clock.deadline - Date.now() - offset.current) + 60);
    return () => { clearInterval(tick); clearTimeout(expiry); };
  }, [clock, sync]);

  function act(action: FocusAction, settings?: FocusSettings) {
    if (clock && !busy) void sync({ revision: clock.revision, workspace, action, settings,
      source: action === "start" ? paper?.source : undefined });
  }

  const phase = clock?.phase ?? "idle";
  const paused = clock?.paused_ms != null;
  const ms = clock ? clock.paused_ms ?? (clock.deadline === null ? clock.focus * 60000 : Math.max(0, clock.deadline - now)) : 0;
  const label = clock ? duration(ms, true) : "–:–";
  const subject = clock?.session ? title(clock.session) : paper?.title ?? "General study";
  const origin = workspaceName(clock?.session?.workspace ?? workspace);
  const mini = panel === "mini";
  const clamp = (n: number) => Math.min(1, Math.max(0, n));
  const slide = (n: number) => `calc(${100*n}% + ${14-28*n}px)`;
  return <aside className="pomodoro surface" aria-label="Pomodoro timer" data-mini={mini} data-phase={phase}
    style={{ left: slide(pos.x), top: slide(pos.y), transform: `translate(${-100*pos.x}%, ${-100*pos.y}%)` }}
    onKeyDown={e => { if (e.key === "Escape") { e.stopPropagation(); setPanel("mini"); } }}>
    <div className="pomo-head">
      <span className="pomo-grip" title="Drag or use arrow keys to move" role="button" tabIndex={0}
        aria-label="Move timer with arrow keys. Press Enter to reset position."
        onKeyDown={e => {
          if (!["ArrowLeft","ArrowRight","ArrowUp","ArrowDown","Enter"," "].includes(e.key)) return;
          e.preventDefault(); e.stopPropagation();
          const next = e.key === "Enter" || e.key === " " ? {x:1,y:1} : {
            x: clamp(pos.x + (e.key === "ArrowLeft" ? -.1 : e.key === "ArrowRight" ? .1 : 0)),
            y: clamp(pos.y + (e.key === "ArrowUp" ? -.1 : e.key === "ArrowDown" ? .1 : 0)),
          };
          setPos(next);
          try { localStorage.setItem(storageKey, JSON.stringify(next)); } catch { /* optional */ }
        }}
        onPointerDown={e => {
          const box = e.currentTarget.closest("aside")!.getBoundingClientRect();
          drag.current = { x: e.clientX - box.left, y: e.clientY - box.top };
          e.currentTarget.setPointerCapture(e.pointerId);
        }}
        onPointerMove={e => {
          if (!drag.current) return;
          const box = e.currentTarget.closest("aside")!.getBoundingClientRect();
          setPos({ x: clamp((e.clientX - drag.current.x - 14) / Math.max(1, innerWidth - box.width - 28)),
            y: clamp((e.clientY - drag.current.y - 14) / Math.max(1, innerHeight - box.height - 28)) });
        }}
        onLostPointerCapture={() => {
          drag.current = null;
          try { localStorage.setItem(storageKey, JSON.stringify(pos)); } catch { /* optional */ }
        }}>⠿</span>
      <span className="visually-hidden" role="status">{phaseLabel[phase]} {phase === "idle" ? "ready" : paused ? "paused" : "running"}</span>
      <button className="pomo-toggle" aria-expanded={!mini} title={subject}
        onClick={() => setPanel(mini ? "timer" : "mini")}>
        <span className="pomo-dot" />{error ? "Reconnect" : phaseLabel[phase]} {paused && "· Paused"}
        {mini ? <b>{label}</b> : <span aria-label="Minimize">−</span>}
      </button>
    </div>
    {!mini && <div className="pomo-body">
      <nav aria-label="Pomodoro">
        {(["timer", "history", "settings"] as const).map(name =>
          <button key={name} aria-pressed={panel === name} onClick={() => setPanel(name)}>{name}</button>)}
      </nav>
      {error && <p role="alert">{error} <button onClick={() => void sync()}>Refresh</button></p>}
      {panel === "history" && <History key={clock?.revision} />}
      {panel === "settings" && clock && (phase === "idle"
        ? <Settings key={clock.revision} clock={clock} save={s => act("settings", s)} busy={busy} />
        : <p>Finish the current timer to change durations.</p>)}
      {panel === "timer" && clock && <>
        <div className="pomo-context">{origin} · {phase === "idle" ? "Next session" : "Started here"}</div>
        <strong className="pomo-title">{subject}</strong>
        <div className="pomo-time" role="timer">{label}</div>
        <div className="pomo-context" aria-live="polite">{paused ? "Paused" : phaseLabel[phase]} · {clock.cycle} of {clock.frequency} toward a long break</div>
        <div className="pomo-actions">
          {phase === "idle" ? <button className="btn" disabled={busy} onClick={() => act("start")}>Start focus</button> : <>
            <button className="btn" disabled={busy} onClick={() => act(paused ? "resume" : "pause")}>{paused ? "Resume" : "Pause"}</button>
            <button className="btn-ghost" disabled={busy} onClick={() => act(phase === "focus" ? "finish" : "skip")}>
              {phase === "focus" ? "Finish early" : "Skip break"}
            </button>
          </>}
        </div>
      </>}
    </div>}
  </aside>;
}

function Settings({ clock, save, busy }: { clock: FocusClock; save: (settings: FocusSettings) => void; busy: boolean }) {
  const fields = [["focus","Focus (min)",180],["short","Short break (min)",60],["long","Long break (min)",120],
    ["frequency","Sessions per long break",12]] as const;
  return <form onSubmit={e => {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    save({focus: Number(data.get("focus")), short: Number(data.get("short")), long: Number(data.get("long")), frequency: Number(data.get("frequency"))});
  }}>
    {fields.map(([name, text, max]) => <label key={name}>{text}
      <input type="number" required name={name} min={1} max={max} defaultValue={clock[name]} /></label>)}
    <p>Breaks start automatically. Start each focus manually. Changing the interval resets the cycle.</p>
    <button className="btn" disabled={busy}>Save settings</button>
  </form>;
}

function History() {
  const [history, setHistory] = useState<StudyHistory>();
  const [filter, setFilter] = useState<{ hash: string; title: string }>();
  const [error, setError] = useState("");
  const [cursor, setCursor] = useState<number>();
  useEffect(() => {
    let live = true;
    setError("");
    focusHistory(cursor, filter?.hash).then(data => {
      if (live) setHistory(old => cursor && old ? { ...data, items: [...old.items, ...data.items] } : data);
    }).catch(e => { if (live) setError(errorText(e)); });
    return () => { live = false; };
  }, [cursor, filter]);
  function select(item?: FocusSession) {
    setHistory(undefined); setCursor(undefined);
    setFilter(item?.document ? { hash: item.document, title: title(item) } : undefined);
  }
  return <div className="pomo-history">
    {filter && <button onClick={() => select()}>← All sessions</button>}
    {error && <p role="alert">{error}</p>}
    {history && <>
      <h3>{duration(history.total_ms)} · {history.count} sessions</h3>
      {filter && <strong>{filter.title}</strong>}
      {!history.count && <p>Completed and stopped focus sessions appear here.</p>}
      {history.items.map(item => <section key={item.id}>
        {!filter && item.document ? <button title="Filter by this paper" onClick={() => select(item)}>{title(item)}</button> : <b>{title(item)}</b>}
        <div>{workspaceName(item.workspace)} · {duration(item.focused_ms ?? 0)} · {item.outcome}</div>
        <small>{new Date(item.started_ms).toLocaleString()}</small>
      </section>)}
      {history.more && <button onClick={() => setCursor(history.items[history.items.length-1]?.id)}>Load older sessions</button>}
    </>}
  </div>;
}
