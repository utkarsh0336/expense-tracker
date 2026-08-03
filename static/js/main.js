// main.js — students will add JavaScript here as features are built

document.addEventListener("DOMContentLoaded", () => {
    const toast = document.getElementById("expense-toast");
    if (toast) {
        const url = new URL(window.location.href);
        url.searchParams.delete("updated");
        window.history.replaceState({}, "", url);
    }
});
