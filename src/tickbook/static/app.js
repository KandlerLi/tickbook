// Delegated on document so it survives hx-boost swapping the body.
document.addEventListener("click", (event) => {
  const opener = event.target.closest("[data-open]");
  if (opener) {
    const dialog = document.getElementById(opener.dataset.open);
    if (dialog) {
      dialog.showModal();
      dialog.querySelector("[autofocus]")?.focus();
    }
    return;
  }
  if (event.target.closest("[data-close]")) {
    event.target.closest("dialog")?.close();
    return;
  }
  // A click on the backdrop lands on the dialog element itself.
  if (event.target instanceof HTMLDialogElement) {
    event.target.close();
  }
});

// Picking a custom colour selects the "custom" option next to it and previews
// the colour live while dragging; saving happens on "change".
document.addEventListener("input", (event) => {
  const input = event.target;
  if (!input.matches('input[type="color"][name="custom"]')) return;
  const radio = input.parentElement.querySelector('input[type="radio"]');
  if (radio) radio.checked = true;
  const form = input.closest("form");
  const category = form?.action.match(/\/settings\/categories\/(\d+)$/);
  if (category) {
    document.querySelectorAll(`.c-${category[1]}`).forEach((el) => el.style.setProperty("--cat", input.value));
  } else if (form?.action.endsWith("/settings/appearance")) {
    const root = document.documentElement.style;
    root.setProperty("--accent", input.value);
    root.setProperty("--accent-2", `color-mix(in oklch, ${input.value} 65%, #1a7fa8)`);
    root.setProperty("--on-accent", onColor(input.value));
  }
});

// Same rule as the server: WCAG relative luminance picks black or white text.
function onColor(hex) {
  const channel = (i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  };
  const lum = 0.2126 * channel(1) + 0.7152 * channel(3) + 0.0722 * channel(5);
  return lum > 0.35 ? "#0c1a14" : "#ffffff";
}

function clearPreview() {
  for (const prop of ["--accent", "--accent-2", "--on-accent"]) {
    document.documentElement.style.removeProperty(prop);
  }
}

// Forms marked data-autosave post on every change; the page then swaps in the
// result (content, theme, user stylesheet) without a reload.
let saving = Promise.resolve();
document.addEventListener("change", (event) => {
  const form = event.target.closest("form[data-autosave]");
  if (!form) return;
  saving = saving.then(() => autosave(form));
});

async function autosave(form) {
  const openDialog = document.querySelector("dialog[open]")?.id;
  const response = await fetch(form.action, { method: "POST", body: new FormData(form) });
  if (!response.ok) {
    toast(document.getElementById("toast")?.dataset.error || "Error", true);
    return;
  }
  const next = new DOMParser().parseFromString(await response.text(), "text/html");
  history.replaceState(null, "", response.url);
  document.documentElement.lang = next.documentElement.lang;
  const theme = next.documentElement.dataset.theme;
  if (theme) document.documentElement.dataset.theme = theme;
  else delete document.documentElement.dataset.theme;
  const css = next.querySelector('link[href^="/user.css"]');
  const current = document.querySelector('link[href^="/user.css"]');
  if (css && current && css.getAttribute("href") !== current.getAttribute("href")) {
    // Keep the live preview until the saved colours have loaded, so nothing flickers.
    current.addEventListener("load", clearPreview, { once: true });
    current.setAttribute("href", css.getAttribute("href"));
  } else {
    clearPreview();
  }
  document.title = next.title;
  const shell = next.querySelector(".shell");
  document.querySelector(".shell").replaceWith(shell);
  window.htmx?.process(shell);
  if (openDialog) document.getElementById(openDialog)?.showModal();
  if (!new URL(response.url).searchParams.has("error")) {
    toast(document.getElementById("toast")?.dataset.saved || "✓");
  }
}

function toast(text, isError = false) {
  const el = document.getElementById("toast");
  if (!el) return;
  el.textContent = text;
  el.classList.toggle("is-error", isError);
  el.classList.remove("show");
  void el.offsetWidth;  // restart the animation
  el.classList.add("show");
}
