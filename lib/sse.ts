/** Server-sent events from a fetch stream. Chunks can cut an event anywhere; comments (": ...") are keep-alives. */
export class SseParser {
  private buffer = "";

  push(chunk: string): { event: string; data: Record<string, unknown> }[] {
    this.buffer += chunk;
    const blocks = this.buffer.split("\n\n");
    this.buffer = blocks.pop() ?? "";
    const out = [];
    for (const block of blocks) {
      let event = "", data = "";
      for (const line of block.split("\n")) {
        if (line.startsWith("event: ")) event = line.slice(7);
        else if (line.startsWith("data: ")) data += line.slice(6);
      }
      if (event && data) out.push({ event, data: JSON.parse(data) });
    }
    return out;
  }
}
