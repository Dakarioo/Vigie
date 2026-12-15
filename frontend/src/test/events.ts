/** Change feed driven by the tests. */
export class FakeEventSource extends EventTarget {
  static opened: FakeEventSource[] = [];
  closed = false;
  onerror: (() => void) | null = null;

  constructor(readonly url: string) {
    super();
    FakeEventSource.opened.push(this);
  }

  static get last(): FakeEventSource {
    const source = FakeEventSource.opened.at(-1);
    if (!source) throw new Error("no change feed was opened");
    return source;
  }

  send(topic: string, data: unknown = {}) {
    this.dispatchEvent(new MessageEvent(topic, { data: JSON.stringify(data) }));
  }

  close() {
    this.closed = true;
  }
}
