import { h, card, eventEl } from "../ui.js";

export default async function activity(root, { bus, get }) {
  const filter = h("select", {}, ["all", "security", "edge_ai", "ml", "chain", "integrity", "device", "batch", "mqtt", "command"].map((k) => h("option", { value: k }, k)));
  const list = h("div");
  root.append(card("Recent anomalies, security and system events", list, { right: filter }));
  let events = await get("/api/events?limit=300");
  const render = () => {
    list.innerHTML = "";
    events.filter((e) => filter.value === "all" || e.kind === filter.value).slice(0, 300).forEach((e) => list.append(eventEl(e)));
  };
  filter.addEventListener("change", render);
  render();
  return bus.on("event", (e) => { events.unshift(e); render(); });
}
