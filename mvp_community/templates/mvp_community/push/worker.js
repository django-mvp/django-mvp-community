// Pages listening here refresh the bell when a push marks a notification read.
const CHANGED = "mvp-community-notifications";

self.addEventListener("push", (event) => {
  const message = event.data ? event.data.json() : {};
  const options = {
    body: message.body || "",
    icon: message.icon,
    data: {
      url: message.url || "/",
      readUrl: message.read_url,
      actions: message.actions || [],
    },
  };
  // One push per notification: a repeat replaces it rather than stacking.
  if (message.tag) options.tag = message.tag;
  // Systems that draw no large image or no buttons ignore these.
  if (message.image) options.image = message.image;
  if (message.actions && message.actions.length) {
    options.actions = message.actions.map(({ action, title }, index) => ({
      // Two buttons can share a kind (two links), so each is named by place.
      action: `${index}:${action}`,
      title,
    }));
  }
  event.waitUntil(self.registration.showNotification(message.title || "", options));
});

async function markRead(readUrl) {
  if (!readUrl) return;
  try {
    const response = await fetch(new URL(readUrl, self.location.origin).href, {
      method: "POST",
      credentials: "omit",
    });
    if (response.ok) new BroadcastChannel(CHANGED).postMessage("changed");
  } catch (error) {
    // Offline: the notification stays unread and is marked read on the site.
  }
}

async function open(url, fallback) {
  // A button opens pages of this site only, whatever address it was sent.
  let target = new URL(url, self.location.origin);
  if (target.origin !== self.location.origin) {
    target = new URL(fallback || "/", self.location.origin);
  }
  return clients.openWindow(target.href);
}

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const data = event.notification.data || {};
  const [index, kind] = (event.action || "").split(":");
  const action = kind ? (data.actions || [])[Number(index)] : null;
  if (kind === "mark_read") {
    event.waitUntil(markRead(data.readUrl));
  } else if (kind === "link" && action) {
    // Opening the window comes first: browsers allow it only right after the click.
    event.waitUntil(Promise.all([open(action.url, data.url), markRead(data.readUrl)]));
  } else {
    // The push itself, or its Open button: open the notification, which marks it read.
    event.waitUntil(open(data.url || "/"));
  }
});
