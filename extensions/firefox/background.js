"use strict";

// The toolbar opens a persistent extension tab; closing a popup must not drop a migration.
browser.action.onClicked.addListener(() => {
  browser.tabs.create({url: browser.runtime.getURL("bridge.html")});
});
