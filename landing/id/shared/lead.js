(() => {
  const reveal = () => {
    document.querySelectorAll(".fade-in").forEach((el) => {
      el.classList.add("visible");
    });
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", reveal);
  } else {
    reveal();
  }

  const forms = document.querySelectorAll("form[data-endpoint]");
  if (!forms.length) return;

  const pickUtm = (params, key) => params.get(key) || "";

  forms.forEach((form) => {
    const status = form.querySelector(".status");
    const button = form.querySelector("button[type='submit']");

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (button) button.disabled = true;
      if (status) status.textContent = "Sende...";

      const endpoint = form.dataset.endpoint;
      const payload = Object.fromEntries(new FormData(form).entries());
      const params = new URLSearchParams(window.location.search);
      payload.page_url = window.location.href;
      payload.page_path = window.location.pathname;
      payload.utm_source = pickUtm(params, "utm_source");
      payload.utm_medium = pickUtm(params, "utm_medium");
      payload.utm_campaign = pickUtm(params, "utm_campaign");

      if (payload.company_website) {
        if (status) status.textContent = "Danke!";
        if (button) button.disabled = false;
        form.reset();
        return;
      }

      try {
        const response = await fetch(endpoint, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });

        if (!response.ok) throw new Error("Request failed");

        if (status) status.textContent = payload.locale === "id" ? "Terima kasih! Kami segera hubungi." : "Danke! Wir melden uns zeitnah.";
        form.reset();
      } catch (error) {
        if (status) status.textContent = payload.locale === "id" ? "Gagal kirim. Coba lagi ya." : "Senden fehlgeschlagen. Bitte erneut versuchen.";
      } finally {
        if (button) button.disabled = false;
      }
    });
  });
})();
