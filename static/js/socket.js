/* Room socket with backoff reconnect and an outbound queue.
   A dropped Wi-Fi on a phone call should cost a second, not the game. */
export class RoomSocket {
  constructor(url, bus) {
    this.url = url;
    this.bus = bus;
    this.queue = [];
    this.attempt = 0;
    this.ws = null;
    this.closedByUs = false;
  }

  connect() {
    const proto = location.protocol === 'https:' ? 'wss' : 'ws';
    this.ws = new WebSocket(`${proto}://${location.host}${this.url}`);

    this.ws.addEventListener('open', () => {
      this.attempt = 0;
      this.bus.emit('socket.open');
      this.queue.splice(0).forEach((frame) => this.ws.send(frame));
    });

    this.ws.addEventListener('message', (event) => {
      let frame;
      try { frame = JSON.parse(event.data); } catch { return; }
      this.bus.emit(frame.type, frame.payload);
    });

    this.ws.addEventListener('close', () => {
      this.bus.emit('socket.close');
      if (this.closedByUs) return;
      const delay = Math.min(8000, 400 * 2 ** this.attempt++);
      setTimeout(() => this.connect(), delay);
    });
  }

  send(type, payload = {}) {
    const frame = JSON.stringify({ type, payload });
    if (this.ws && this.ws.readyState === WebSocket.OPEN) this.ws.send(frame);
    else this.queue.push(frame);
  }

  close() { this.closedByUs = true; this.ws?.close(); }
}
