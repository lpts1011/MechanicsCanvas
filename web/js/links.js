// What is on screen lives in the address: #p=<problem>&try=1

export function toFragment({text, tryFirst = false}) {
  if (!text) return "";
  const parts = [`p=${encodeURIComponent(text)}`];
  if (tryFirst) parts.push("try=1");
  return `#${parts.join("&")}`;
}

export function fromFragment(fragment) {
  const found = {text: "", tryFirst: false};
  for (const part of fragment.replace(/^#/, "").split("&")) {
    const [name, ...rest] = part.split("=");
    let value = rest.join("=");
    try {
      value = decodeURIComponent(value);
    } catch {
      // A link cut in the middle of a sign: keep what there is.
    }
    if (name === "p") found.text = value;
    else if (name === "try") found.tryFirst = value === "1";
  }
  return found;
}

export function address(state) {
  return location.href.split("#")[0] + toFragment(state);
}
