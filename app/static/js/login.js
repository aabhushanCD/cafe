/* Minimal shared-PIN login screen. */

const form = document.getElementById("login-form");
const pin = document.getElementById("pin");
const button = document.getElementById("login-button");
const errorBox = document.getElementById("login-error");

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const value = pin.value.trim();
  if (!value) return;

  button.disabled = true;
  button.textContent = "Checking...";
  errorBox.textContent = "";

  try {
    const response = await fetch("/api/staff/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pin: value }),
    });
    const body = await response.json().catch(() => null);

    if (!response.ok) {
      const message =
        body && body.error ? body.error.message : `Login failed (${response.status})`;
      errorBox.textContent = message;
      pin.value = "";
      pin.focus();
      return;
    }

    window.location.href = "/staff";
  } catch {
    errorBox.textContent = "Could not reach the server. Is it running?";
  } finally {
    button.disabled = false;
    button.textContent = "Open board";
  }
});
