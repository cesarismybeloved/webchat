(function () {
  "use strict";
  const view = new window.Monika.ChatView({
    messagesUrl: "/api/chat/messages",
    imagesUrl: "/api/chat/images",
    peerName: "Monika",
  });
  view.start();
})();
