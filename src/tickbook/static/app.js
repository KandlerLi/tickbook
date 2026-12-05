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

// Picking a custom colour selects the "custom" option next to it.
document.addEventListener("input", (event) => {
  if (event.target.matches('input[type="color"][name="custom"]')) {
    const radio = event.target.parentElement.querySelector('input[type="radio"]');
    if (radio) radio.checked = true;
  }
});
