// LiveClient (Fig. 8, Table 18, Fig. 12 and 15): opens the socket, sends auth (token never in the URL),
// subscribes to the topics, pings every 20 s, and reconnects after 1, 2, 4, 8 ... up to 30 s,
// then sends resume with the last seq of each topic.
import type { LiveEvent } from "@/api/types";
import { useAuthStore } from "@/store/AuthStore";
import { useHouseStore } from "@/store/HouseStore";

type Listener = (ev: LiveEvent) => void;

class LiveClientImpl {
  private socket: WebSocket | null = null;
  private topics = new Set<string>(["houses:mine", "reports:me"]);
  private lastSeq: Record<string, number> = {};
  private listeners = new Set<Listener>();
  private attempt = 0;
  private ping: ReturnType<typeof setInterval> | null = null;
  private timer: ReturnType<typeof setTimeout> | null = null;
  private stopped = true;

  connect() {
    this.stopped = false;
    const token = useAuthStore.getState().accessToken;
    if (!token || this.socket) return;
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}/ws/v1/live`);
    this.socket = ws;
    useHouseStore.getState().setLive("connecting");
    ws.onopen = () => ws.send(JSON.stringify({ type: "auth", token: useAuthStore.getState().accessToken }));
    ws.onmessage = (m) => this.onMessage(JSON.parse(m.data));
    ws.onclose = () => this.onClose();
    ws.onerror = () => ws.close();
  }

  private onMessage(msg: LiveEvent) {
    if (msg.type === "auth.ok") {
      const wasReconnect = this.attempt > 0;
      this.attempt = 0;
      useHouseStore.getState().setLive("live");
      this.send({ type: "subscribe", topics: [...this.topics] });
      if (wasReconnect && Object.keys(this.lastSeq).length) this.send({ type: "resume", lastSeq: this.lastSeq });
      this.ping = setInterval(() => this.send({ type: "ping" }), 20_000);
      return;
    }
    if (msg.type === "error" || msg.type === "pong" || msg.type === "subscribed" || msg.type === "resumed") return;
    if (msg.topic && msg.seq) {
      if ((this.lastSeq[msg.topic] ?? 0) >= msg.seq) return; // already seen (resume overlap)
      this.lastSeq[msg.topic] = msg.seq;
    }
    useHouseStore.getState().applyEvent(msg);
    this.listeners.forEach((l) => l(msg));
  }

  private onClose() {
    if (this.ping) clearInterval(this.ping);
    this.socket = null;
    if (this.stopped) return;
    useHouseStore.getState().setLive("paused");
    const delay = Math.min(30_000, 1000 * 2 ** this.attempt);
    this.attempt += 1;
    this.timer = setTimeout(() => this.connect(), delay);
  }

  private send(m: unknown) {
    if (this.socket?.readyState === WebSocket.OPEN) this.socket.send(JSON.stringify(m));
  }

  subscribe(topics: string[]) {
    topics.forEach((t) => this.topics.add(t));
    this.send({ type: "subscribe", topics });
  }

  onEvent(l: Listener) {
    this.listeners.add(l);
    return () => { this.listeners.delete(l); };
  }

  disconnect() {
    this.stopped = true;
    if (this.timer) clearTimeout(this.timer);
    this.socket?.close();
    this.socket = null;
    this.lastSeq = {};
  }
}

export const LiveClient = new LiveClientImpl();
