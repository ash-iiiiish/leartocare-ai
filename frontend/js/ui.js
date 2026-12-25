// DOM helpers. All message text is inserted with textContent, never as HTML.

export const $ = (id) => document.getElementById(id);

export function fillBars() {
  for (const element of document.querySelectorAll("[data-bars]")) {
    element.replaceChildren(
      ...Array.from({ length: Number(element.dataset.bars) }, () => document.createElement("i")),
    );
  }
}

export function setLevels(element, levels) {
  [...element.children].forEach((bar, i) => {
    bar.style.height = levels ? `${4 + levels[i] * 26}px` : "";
  });
}

function textElement(tag, className, text) {
  const element = document.createElement(tag);
  element.className = className;
  element.textContent = text;
  return element;
}

function append(item) {
  const list = $("transcript");
  list.append(item);
  list.scrollTop = list.scrollHeight;
  return item;
}

export function addBubble(speaker, text, actions = []) {
  const item = textElement("li", `bubble ${speaker}`, "");
  item.append(
    textElement("div", "bubble-who", { student: "You", margaret: "Margaret", system: "LearnToCare" }[speaker]),
    textElement("div", "bubble-text", text),
  );
  if (actions.length) {
    const row = textElement("div", "bubble-actions", "");
    for (const { label, run } of actions) {
      const button = textElement("button", "", label);
      button.type = "button";
      button.addEventListener("click", () => run(button));
      row.append(button);
    }
    item.append(row);
  }
  return append(item);
}

export function addTyping() {
  const item = textElement("li", "bubble margaret typing", "");
  item.setAttribute("aria-label", "Margaret is thinking");
  item.append(...Array.from({ length: 3 }, () => document.createElement("span")));
  return append(item);
}

export function showAlert(message, id = "alert") {
  $(id).textContent = message || "";
  $(id).hidden = !message;
}

export function setMood(mood) {
  const labels = { hesitant: "Feeling hesitant", uneasy: "Feeling uneasy", upset: "Feeling upset", reassured: "Feeling reassured" };
  $("mood").textContent = labels[mood] || "";
  $("mood").dataset.mood = mood;
}

export function showSupport(support) {
  $("support").hidden = !support;
  if (!support) return;
  $("support-emergency").textContent = support.emergency;
  $("support-contacts").replaceChildren(
    ...support.contacts.map((contact) => textElement("li", "", contact)),
  );
  $("support-trainer").textContent = support.trainer ? `Your trainer: ${support.trainer}` : "";
}
