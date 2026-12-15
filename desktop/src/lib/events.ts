import type { RunEvent } from "@/types/api";

/**
 * Deduplicate and chronologically order RunEvents across live SSE pushes and catch-up polls.
 */
export function mergeEvents(existing: RunEvent[], incoming: RunEvent[]): RunEvent[] {
  if (incoming.length === 0) return existing;
  const byId = new Map<string, RunEvent>();
  for (const ev of [...existing, ...incoming]) {
    const key =
      ev.event_id !== null && ev.event_id !== undefined
        ? `id:${ev.event_id}`
        : `tmp:${ev.step_no}:${ev.event_type}:${ev.created_at}`;
    byId.set(key, ev);
  }
  return Array.from(byId.values()).sort((a, b) => {
    const ida = a.event_id ?? Number.MAX_SAFE_INTEGER;
    const idb = b.event_id ?? Number.MAX_SAFE_INTEGER;
    return ida - idb;
  });
}
