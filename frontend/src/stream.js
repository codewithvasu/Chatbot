// An HTTP read can end in the middle of a JSON line or a UTF-8 character.
export async function consumeEvents(body, receive) {
  if (!body) throw new Error("No stream received.");
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let pending = "";
  try {
    while (true) {
      const { value, done } = await reader.read();
      pending += decoder.decode(value, { stream: !done });
      const lines = pending.split("\n");
      pending = done ? "" : lines.pop();
      for (const line of lines) {
        if (!line.trim()) continue;
        const event = JSON.parse(line);
        if (event.type === "error") throw new Error(event.message || "Generation failed.");
        if (event.type === "done") return;
        receive(event);
      }
      if (done) throw new Error("The connection ended before the answer was complete.");
    }
  } finally {
    await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}
