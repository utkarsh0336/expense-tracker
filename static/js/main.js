// main.js — students will add JavaScript here as features are built

document.addEventListener("DOMContentLoaded", () => {
    const url = new URL(window.location.href);
    let shouldReplaceState = false;

    if (document.getElementById("expense-updated-toast")) {
        url.searchParams.delete("updated");
        shouldReplaceState = true;
    }
    if (document.getElementById("expense-deleted-toast")) {
        url.searchParams.delete("deleted");
        shouldReplaceState = true;
    }
    if (shouldReplaceState) {
        window.history.replaceState({}, "", url);
    }

    document.querySelectorAll(".delete-form").forEach((form) => {
        form.addEventListener("submit", (event) => {
            if (!confirm("Delete this expense? This cannot be undone.")) {
                event.preventDefault();
            }
        });
    });
});
