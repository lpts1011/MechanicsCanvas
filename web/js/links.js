// What is on screen lives in the address: #p=<problem>&q=<question in words>&try=1

const USUAL_G = "9.8";

// The g that a problem in the exact notation is solved with.
export const gOf = (text) => /;\s*g = ([\d.]+)/.exec(text)?.[1] ?? USUAL_G;

export function toFragment({text, question = "", tryFirst = false}) {
  if (!text) return "";
  const parts = [`p=${encodeURIComponent(text)}`];
  if (question) parts.push(`q=${encodeURIComponent(question)}`);
  if (tryFirst) parts.push("try=1");
  return `#${parts.join("&")}`;
}

export function fromFragment(fragment) {
  const found = {text: "", question: "", tryFirst: false};
  for (const part of fragment.replace(/^#/, "").split("&")) {
    const [name, ...rest] = part.split("=");
    let value = rest.join("=");
    try {
      value = decodeURIComponent(value);
    } catch {
      // A link cut in the middle of a sign: keep what there is.
    }
    if (name === "p") found.text = value;
    else if (name === "q") found.question = value;
    else if (name === "try") found.tryFirst = value === "1";
  }
  return found;
}

export function address(state) {
  return location.href.split("#")[0] + toFragment(state);
}
