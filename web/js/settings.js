// How answers are written. Remembered in this browser, if it lets us.

const KEY = "mechanicscanvas.settings";
const USUAL = {g: "9.8", figures: "3", normal: "N", weight: "W", friction: "f"};
const ALLOWED = {
  g: ["9.8", "9.81", "10"],
  figures: ["2", "3", "4"],
  normal: ["N", "R", "F_N"],
  weight: ["W", "mg", "F_g"],
  friction: ["f", "F_f"],
};

function stored() {
  try {
    return JSON.parse(localStorage.getItem(KEY)) || {};
  } catch {
    return {};
  }
}

export const settings = {...USUAL};
for (const [name, value] of Object.entries(stored())) {
  if (ALLOWED[name]?.includes(value)) settings[name] = value;
}

export function engineStyle() {
  const {figures, normal, weight, friction} = settings;
  return {figures: Number(figures), normal, weight, friction};
}

export function setUpSettings(onchange) {
  const dialog = document.getElementById("settings");
  const form = dialog.querySelector("form");
  document.getElementById("open-settings").addEventListener("click", () => {
    for (const [name, value] of Object.entries(settings)) form.elements[name].value = value;
    dialog.showModal();
  });
  form.addEventListener("change", (event) => {
    const {name, value} = event.target;
    settings[name] = value;
    try {
      localStorage.setItem(KEY, JSON.stringify(settings));
    } catch {
      // Private windows may refuse; the choice then lasts until the page is closed.
    }
    onchange(name);
  });
}
