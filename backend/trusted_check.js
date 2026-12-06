const token = location.hash.slice(1);
const question = document.getElementById("question");
const statusText = document.getElementById("status");
const choices = document.getElementById("choices");
async function post(action, data) {
  const response = await fetch("/public/trusted-check/" + action, {
    method: "POST", credentials: "omit", cache: "no-store",
    headers: {"Content-Type": "application/json"}, body: JSON.stringify({token, ...data})
  });
  if (response.status === 410) throw new Error("This link is closed or expired.");
  if (!response.ok) throw new Error("Sangi couldn’t check the link. Please try again.");
  return response.json();
}
async function openCheck() {
  try {
    if (!/^[A-Za-z0-9_-]{43}$/.test(token)) throw new Error("This link is incomplete.");
    const result = await post("open", {});
    question.textContent = result.question;
    statusText.textContent = "Choose an answer to send back to the person who asked.";
    choices.hidden = false;
  } catch (error) {
    question.textContent = "Check unavailable";
    statusText.textContent = error.message;
  }
}
choices.addEventListener("click", async event => {
  const answer = event.target.dataset.answer;
  if (!answer) return;
  const buttons = choices.querySelectorAll("button");
  buttons.forEach(button => button.disabled = true);
  try {
    await post("answer", {answer});
    choices.hidden = true;
    question.textContent = "Your answer was recorded";
    statusText.textContent = "The person who asked can now see your reply in Sangi.";
    history.replaceState(null, "", location.pathname);
  } catch (error) {
    statusText.textContent = error.message;
    buttons.forEach(button => button.disabled = false);
  }
});
openCheck();
