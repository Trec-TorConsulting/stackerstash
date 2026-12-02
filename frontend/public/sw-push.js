/* Web Push + notification click handlers, imported into the Workbox-generated service worker. */
self.addEventListener("push", (event) => {
  let data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch (_err) {
    data = { title: "Stacker Stash alert", body: event.data ? event.data.text() : "" };
  }
  const title = data.title || "Stacker Stash alert";
  const options = {
    body: data.body || "",
    icon: "/icon-192.png",
    badge: "/favicon-32x32.png",
    tag: data.rule_id || "stackerstash-alert",
    data: { url: data.url || "/alerts" },
  };
  event.waitUntil(self.registration.showNotification(title, options));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const rawUrl = (event.notification.data && event.notification.data.url) || "/alerts";
  // Only ever navigate to same-origin paths.
  const target = new URL(rawUrl, self.location.origin);
  const url = target.origin === self.location.origin ? target.href : self.location.origin + "/alerts";
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((clients) => {
      for (const client of clients) {
        if (client.url === url && "focus" in client) return client.focus();
      }
      for (const client of clients) {
        if ("navigate" in client && "focus" in client) {
          return client.navigate(url).then((c) => (c ? c.focus() : undefined));
        }
      }
      return self.clients.openWindow ? self.clients.openWindow(url) : undefined;
    })
  );
});
