// Draws the assessment. All text is inserted with textContent.

import { $ } from "./ui.js";

const TITLES = { communication: "Communication", consent: "Consent", dignity: "Dignity" };
const REASONS = {
  support: "This session stopped for support, so it isn't scored. Looking after yourself comes first.",
  check_in: "This session stopped at a check-in, so it isn't scored.",
  insufficient: "The conversation was too short to score. Try at least 3 messages.",
  no_evidence: "Some areas couldn't be backed by your own words, so they aren't scored.",
};
const SPEAKERS = { student: "You", margaret: "Margaret", system: "LearnToCare" };

function el(tag, text = "", className = "") {
  const element = document.createElement(tag);
  element.textContent = text;
  element.className = className;
  return element;
}

function list(title, items) {
  if (!items.length) return [];
  const ul = el("ul");
  ul.append(...items.map((item) => el("li", item)));
  return [el("h4", title), ul];
}

function card(name, result) {
  const article = el("article", "", "card score-card");
  const head = el("div", "", "score-head");
  head.append(el("h3", TITLES[name]), el("span", result.score === null ? "Not scored" : `${result.score}/10`, "score"));
  article.append(
    head,
    el("p", result.explanation),
    ...list("What went well", result.positives),
    ...list("To try next time", result.improvements),
    ...list("From your words", result.evidence.map((item) => `“${item.quote}”`)),
  );
  return article;
}

export function renderFeedback(assessment, messages = []) {
  const parts = [];
  if (assessment.reason) parts.push(el("p", REASONS[assessment.reason], "note"));
  for (const name of Object.keys(TITLES)) {
    if (assessment[name]) parts.push(card(name, assessment[name]));
  }
  if (assessment.communication) {
    parts.push(el("p", "AI practice feedback, not a formal grade. Discuss it with your trainer.", "muted"));
  }
  const transcript = el("details", "", "card");
  const lines = el("ul", "", "lines");
  for (const message of messages) {
    const line = el("li");
    line.append(el("strong", `${SPEAKERS[message.speaker]}: `), el("span", message.text));
    lines.append(line);
  }
  transcript.append(el("summary", "Read the conversation"), lines);
  parts.push(transcript);
  $("feedback-body").replaceChildren(...parts);
}
