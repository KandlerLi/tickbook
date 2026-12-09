// A freshly created token is shown once: bring it into view and select it, since the
// boosted form keeps the scroll position where the dialog was.
document.addEventListener("htmx:afterSettle", () => {
  const box = document.getElementById("new-token");
  if (!box) return;
  box.scrollIntoView({ block: "center" });
  box.querySelector("input")?.select();
});

// The undo offer after ticking or removing: drop its query from the address, so a reload
// doesn't offer it again, and let it fade after a while.
function settleUndo() {
  const offer = document.querySelector(".undo-toast:not(.gone)");
  if (!offer) return;
  const url = new URL(location.href);
  for (const name of ["undo", "key", "amount", "on"]) url.searchParams.delete(name);
  history.replaceState(history.state, "", url);
  setTimeout(() => offer.classList.add("gone"), 6000);
}
document.addEventListener("htmx:afterSettle", settleUndo);
document.addEventListener("DOMContentLoaded", settleUndo);

// Delegated on document so it survives hx-boost swapping the body.
document.addEventListener("click", (event) => {
  const opener = event.target.closest("[data-open]");
  if (opener) {
    const dialog = document.getElementById(opener.dataset.open);
    if (dialog) {
      // On a touch screen a focused field brings up the keyboard over half the dialog.
      if (matchMedia("(pointer: coarse)").matches) {
        dialog.querySelectorAll("[autofocus]").forEach((field) => field.removeAttribute("autofocus"));
      }
      dialog.showModal();
      dialog.querySelector("[autofocus]")?.focus();
    }
    return;
  }
  const copier = event.target.closest("[data-copy]");
  if (copier) {
    const field = document.getElementById(copier.dataset.copy);
    navigator.clipboard?.writeText(field.value).then(
      () => toast(copier.dataset.copied),
      () => { field.select(); },
    );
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

// Lists marked data-sort-url are reordered with the .grip handle (pointer: mouse,
// touch and pen alike; keyboard: arrow keys) and post their new order there.
document.addEventListener("pointerdown", (event) => {
  const grip = event.target.closest(".grip");
  if (!grip || event.button !== 0) return;
  const item = grip.closest("li");
  const list = item.parentElement;
  event.preventDefault();
  grip.setPointerCapture(event.pointerId);
  const before = sortKeys(list);
  item.classList.add("dragging");
  document.body.classList.add("sorting");
  let lastY = event.clientY;
  let scrolling = 0;

  // The neighbours move, never the dragged item: taking it out of the document,
  // even for a moment, drops the pointer capture and ends the drag.
  const middle = (li) => {
    const box = li.getBoundingClientRect();
    return box.top + box.height / 2;
  };
  const place = () => {
    let prev, next;
    while ((prev = item.previousElementSibling) && lastY < middle(prev)) {
      list.insertBefore(prev, item.nextElementSibling);
    }
    while ((next = item.nextElementSibling) && lastY > middle(next)) {
      list.insertBefore(next, item);
    }
  };
  // Near the window's edge the page scrolls, so long lists work on a phone too.
  const autoScroll = () => {
    const edge = 60;
    const step = lastY < edge ? -8 : lastY > innerHeight - edge ? 8 : 0;
    if (step) {
      scrollBy(0, step);
      place();
    }
    scrolling = requestAnimationFrame(autoScroll);
  };
  scrolling = requestAnimationFrame(autoScroll);

  const move = (e) => {
    lastY = e.clientY;
    place();
  };
  const end = () => {
    cancelAnimationFrame(scrolling);
    grip.removeEventListener("pointermove", move);
    grip.removeEventListener("pointerup", end);
    grip.removeEventListener("pointercancel", end);
    item.classList.remove("dragging");
    document.body.classList.remove("sorting");
    if (sortKeys(list).join() !== before.join()) saveOrder(list);
  };
  grip.addEventListener("pointermove", move);
  grip.addEventListener("pointerup", end);
  grip.addEventListener("pointercancel", end);
});

document.addEventListener("keydown", (event) => {
  const grip = event.target.closest?.(".grip");
  if (!grip || (event.key !== "ArrowUp" && event.key !== "ArrowDown")) return;
  event.preventDefault();
  const item = grip.closest("li");
  const list = item.parentElement;
  const prev = item.previousElementSibling;
  const next = item.nextElementSibling;
  if (event.key === "ArrowUp" && prev) {
    list.insertBefore(prev, next);
  } else if (event.key === "ArrowDown" && next) {
    list.insertBefore(next, item);
  } else {
    return;
  }
  saveOrder(list);
});

function sortKeys(list) {
  return [...list.children].map((li) => li.dataset.key);
}

let ordering = Promise.resolve();
function saveOrder(list) {
  const body = new FormData();
  for (const key of sortKeys(list)) body.append("key", key);
  ordering = ordering.then(async () => {
    const response = await fetch(list.dataset.sortUrl, { method: "POST", body }).catch(() => null);
    const el = document.getElementById("toast");
    if (response?.ok) {
      toast(el?.dataset.ordered || "✓");
    } else {
      toast(el?.dataset.error || "Error", true);
      setTimeout(() => location.reload(), 1200);
    }
  });
}

// Amount fields group thousands while typing (1.170,50 or 1,170.50, as the book's number
// format), keeping the caret after the same digit. The server reads either form.
document.addEventListener("input", (event) => {
  const field = event.target;
  if (!field.matches?.('input[inputmode="decimal"]')) return;
  const dec = field.closest("[data-decimal]")?.dataset.decimal ?? ".";
  const group = dec === "," ? "." : ",";
  let text = field.value;
  let caret = field.selectionStart ?? text.length;
  // The other separator typed while there is no decimal yet means the decimal.
  if (event.data === group && !text.includes(dec)) {
    text = text.slice(0, caret - 1) + dec + text.slice(caret);
  }
  const kept = (s) => s.replace(new RegExp(`[^0-9\\-${dec === "." ? "\\." : ","}]`, "g"), "");
  const before = kept(text.slice(0, caret)).length;
  const sign = text.trimStart().startsWith("-") ? "-" : "";
  const [whole, ...rest] = text.split(dec);
  const digits = whole.replace(/\D/g, "");
  let out = sign + digits.replace(/\B(?=(\d{3})+(?!\d))/g, group);
  if (rest.length) out += dec + rest.join("").replace(/\D/g, "").slice(0, 2);
  if (out === field.value) return;
  field.value = out;
  let pos = 0;
  for (let n = 0; pos < out.length && n < before; pos++) if (out[pos] !== group) n++;
  field.setSelectionRange(pos, pos);
});

// Adding to or subtracting from a balance starts from an empty amount, not the
// prefilled balance; back on "new balance" the balance returns.
document.addEventListener("change", (event) => {
  if (!event.target.matches('.balance-mode input[name="mode"]')) return;
  const amount = event.target.form.elements.amount;
  amount.value = event.target.value === "set" ? amount.defaultValue : "";
  amount.focus();
});
