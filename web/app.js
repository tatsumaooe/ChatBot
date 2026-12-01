// ChatBot web UI: chats are saved in the browser, replies come from /api/chat.

(function () {
  "use strict";

  // ---------- Settings ----------

  var CHATS_KEY = "chatbot.chats.v2";
  var OLD_KEY = "chatbot.conversation.v1";   // single chat from the old UI
  var STATS_KEY = "chatbot.stats.v1";
  var COACH_KEY = "chatbot.coach";
  var SHARE_KEY = "chatbot.share";   // "on", "off", or not asked yet
  var THEME_KEY = "chatbot.theme";

  var HISTORY_PAIRS = 3;       // previous exchanges sent as context
  var MIN_THINK_MS = 450;      // an instant reply feels robotic
  var MAX_CHATS = 50;
  var MAX_MESSAGES = 200;
  var TITLE_CHARS = 40;

  var WELCOME_TITLES = [
    "What's up?",
    "Hey, what's going on?",
    "How's your day going?",
    "What's new with you?"
  ];

  var THINKING = ["Thinking", "Typing", "One sec"];

  // Heading on the card that shows a grammar fix
  var TIP_TITLES = [
    "Quick fix",
    "Small correction",
    "Try saying it like this",
    "English tip"
  ];

  // [title, subtitle, message sent]
  var SUGGESTIONS = [
    ["Work was rough", "Vent about your day", "ugh work was so stressful today"],
    ["Exam tomorrow", "Get a few study tips", "I have an exam tomorrow"],
    ["Practice English", "Chat and get corrections", "Can you help me with my English?"],
    ["Tell me a joke", "A quick laugh", "Tell me a joke"],
    ["Teach me slang", "Words people actually use", "Teach me some slang"],
    ["Would you rather", "Pick between two weird options", "would you rather"],
    ["Fun fact", "Something random", "tell me a fun fact"],
    ["I'm bored", "Let's fix that", "I'm bored"],
    ["What should I eat?", "Help me decide", "what should I eat for dinner"],
    ["Roast me", "Nothing too mean", "Roast me"]
  ];

  var SLANG_QUESTION =
    /\bwhat('?s| does| do| is)?\b.+\bmeans?\b|\bwhat means\b|\bmeaning of\b|\bdefine\b/i;

  // ---------- Elements ----------

  function $(id) {
    return document.getElementById(id);
  }

  var app = $("app");
  var sidebar = $("sidebar");
  var scrim = $("scrim");
  var chatListEl = $("chat-list");
  var searchEl = $("search");
  var scroller = $("scroller");
  var threadEl = $("thread");
  var welcomeEl = $("welcome");
  var suggestionsEl = $("suggestions");
  var form = $("form");
  var input = $("input");
  var sendBtn = $("send");
  var counterEl = $("counter");
  var coachBtn = $("coach-toggle");
  var toBottomBtn = $("to-bottom");
  var toastEl = $("toast");

  // ---------- State ----------

  // store.chats: [{id, title, created, updated, messages: [...]}]
  // message: {role: "user" | "bot" | "tip", text, error?, laughed?, corrected?, tips?}
  var store = loadChats();
  var stats = loadJSON(STATS_KEY, { fixes: 0, slang: 0, days: [] });
  var coachOn = getItem(COACH_KEY) !== "off";
  var shareSetting = getItem(SHARE_KEY);
  var shareOn = shareSetting === "on";
  var busy = false;
  var typingTimer = null;

  // ---------- Storage helpers ----------

  function getItem(key) {
    try {
      return localStorage.getItem(key);
    } catch (e) {
      return null;
    }
  }

  function setItem(key, value) {
    try {
      localStorage.setItem(key, value);
    } catch (e) {
      // storage full or disabled: the chat still works until reload
    }
  }

  function loadJSON(key, fallback) {
    try {
      var value = JSON.parse(getItem(key));
      return value && typeof value === "object" ? value : fallback;
    } catch (e) {
      return fallback;
    }
  }

  function newId() {
    return Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
  }

  function makeChat() {
    var now = Date.now();
    return { id: newId(), title: "New chat", created: now, updated: now, messages: [] };
  }

  function loadChats() {
    var saved = loadJSON(CHATS_KEY, null);
    if (saved && Array.isArray(saved.chats)) {
      saved.chats = saved.chats.filter(function (c) {
        return c && Array.isArray(c.messages);
      });
      if (!saved.chats.length) saved.chats.push(makeChat());
      if (!findChat(saved, saved.activeId)) saved.activeId = saved.chats[0].id;
      return saved;
    }

    // First visit, or moving over the one chat saved by the old UI
    var chat = makeChat();
    var old = loadJSON(OLD_KEY, null);
    if (Array.isArray(old)) {
      chat.messages = old.filter(function (m, i) {
        return !(i === 0 && m.role === "bot");   // drop the old welcome message
      });
      var firstUser = chat.messages.filter(function (m) { return m.role === "user"; })[0];
      if (firstUser) chat.title = makeTitle(firstUser.text);
    }
    return { chats: [chat], activeId: chat.id };
  }

  function saveChats() {
    store.chats.sort(function (a, b) { return b.updated - a.updated; });
    store.chats = store.chats.slice(0, MAX_CHATS);
    store.chats.forEach(function (c) {
      c.messages = c.messages.slice(-MAX_MESSAGES);
    });
    setItem(CHATS_KEY, JSON.stringify(store));
  }

  function findChat(s, id) {
    for (var i = 0; i < s.chats.length; i++) {
      if (s.chats[i].id === id) return s.chats[i];
    }
    return null;
  }

  function activeChat() {
    return findChat(store, store.activeId);
  }

  function makeTitle(text) {
    var t = text.replace(/\s+/g, " ").trim();
    return t.length > TITLE_CHARS ? t.slice(0, TITLE_CHARS - 1) + "…" : t || "New chat";
  }

  function pick(list) {
    return list[Math.floor(Math.random() * list.length)];
  }

  // ---------- Stats ("English glow-up") ----------

  function dayKey(date) {
    var d = date || new Date();
    return d.getFullYear() + "-" + (d.getMonth() + 1) + "-" + d.getDate();
  }

  function streak() {
    var days = {};
    (stats.days || []).forEach(function (d) { days[d] = true; });
    var date = new Date();
    if (!days[dayKey(date)]) date.setDate(date.getDate() - 1);   // today not done yet
    var count = 0;
    while (days[dayKey(date)]) {
      count++;
      date.setDate(date.getDate() - 1);
    }
    return count;
  }

  function bumpStat(name) {
    stats[name] = (stats[name] || 0) + 1;
    saveStats();
    renderStats(name);
  }

  function markToday() {
    stats.days = stats.days || [];
    var today = dayKey();
    if (stats.days.indexOf(today) === -1) {
      stats.days.push(today);
      stats.days = stats.days.slice(-400);
      saveStats();
      renderStats("streak");
    }
  }

  function saveStats() {
    setItem(STATS_KEY, JSON.stringify(stats));
  }

  function renderStats(changed) {
    $("stat-streak").textContent = streak();
    $("stat-fixes").textContent = stats.fixes || 0;
    $("stat-slang").textContent = stats.slang || 0;
    if (changed) {
      var el = $("stat-" + changed).parentNode;
      el.classList.remove("bump");
      void el.offsetWidth;   // restart the animation
      el.classList.add("bump");
    }
  }

  // ---------- Sidebar: chat list ----------

  function groupName(time) {
    var startOfToday = new Date();
    startOfToday.setHours(0, 0, 0, 0);
    var days = (startOfToday - new Date(time).setHours(0, 0, 0, 0)) / 86400000;
    if (days <= 0) return "Today";
    if (days <= 1) return "Yesterday";
    if (days <= 7) return "Previous 7 days";
    if (days <= 30) return "Previous 30 days";
    return "Older";
  }

  function chatMatches(chat, query) {
    if (!query) return true;
    if (chat.title.toLowerCase().indexOf(query) !== -1) return true;
    return chat.messages.some(function (m) {
      return (m.text || "").toLowerCase().indexOf(query) !== -1;
    });
  }

  function renderChatList() {
    chatListEl.textContent = "";
    var query = searchEl.value.trim().toLowerCase();
    var lastGroup = null;
    var shown = 0;

    store.chats.forEach(function (chat) {
      if (!chat.messages.length || !chatMatches(chat, query)) return;

      var group = groupName(chat.updated);
      if (group !== lastGroup) {
        var label = document.createElement("p");
        label.className = "group-label";
        label.textContent = group;
        chatListEl.appendChild(label);
        lastGroup = group;
      }

      chatListEl.appendChild(chatItem(chat));
      shown++;
    });

    if (!shown) {
      var empty = document.createElement("p");
      empty.className = "empty-list";
      empty.textContent = query ? "No chats match that." : "Your chats will show up here.";
      chatListEl.appendChild(empty);
    }
  }

  function chatItem(chat) {
    var item = document.createElement("div");
    item.className = "chat-item" + (chat.id === store.activeId ? " active" : "");

    var link = document.createElement("button");
    link.type = "button";
    link.className = "chat-link";
    link.textContent = chat.title;
    link.title = chat.title;
    if (chat.id === store.activeId) link.setAttribute("aria-current", "page");
    link.addEventListener("click", function () {
      openChat(chat.id);
    });

    var actions = document.createElement("div");
    actions.className = "chat-actions";

    var rename = document.createElement("button");
    rename.type = "button";
    rename.appendChild(icon("M4 20l1-4L16.5 4.5a2.1 2.1 0 0 1 3 3L8 19Z"));
    rename.title = "Rename";
    rename.setAttribute("aria-label", "Rename chat: " + chat.title);
    rename.addEventListener("click", function () {
      startRename(item, chat);
    });

    var del = document.createElement("button");
    del.type = "button";
    del.appendChild(icon("M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13"));
    del.title = "Delete";
    del.setAttribute("aria-label", "Delete chat: " + chat.title);
    del.addEventListener("click", function () {
      deleteChat(chat);
    });

    actions.appendChild(rename);
    actions.appendChild(del);
    item.appendChild(link);
    item.appendChild(actions);
    return item;
  }

  function icon(path) {
    var ns = "http://www.w3.org/2000/svg";
    var svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("width", "15");
    svg.setAttribute("height", "15");
    svg.setAttribute("aria-hidden", "true");
    var line = document.createElementNS(ns, "path");
    line.setAttribute("d", path);
    line.setAttribute("fill", "none");
    line.setAttribute("stroke", "currentColor");
    line.setAttribute("stroke-width", "2");
    line.setAttribute("stroke-linejoin", "round");
    line.setAttribute("stroke-linecap", "round");
    svg.appendChild(line);
    return svg;
  }

  function startRename(item, chat) {
    var field = document.createElement("input");
    field.className = "rename-input";
    field.value = chat.title;
    field.maxLength = 60;
    field.setAttribute("aria-label", "New chat name");
    item.textContent = "";
    item.appendChild(field);
    field.focus();
    field.select();

    var done = false;
    function finish(keep) {
      if (done) return;
      done = true;
      var value = field.value.trim();
      if (keep && value) {
        chat.title = value.slice(0, 60);
        saveChats();
      }
      renderChatList();
    }

    field.addEventListener("keydown", function (e) {
      if (e.key === "Enter") finish(true);
      if (e.key === "Escape") finish(false);
    });
    field.addEventListener("blur", function () {
      finish(true);
    });
  }

  function deleteChat(chat) {
    if (busy && chat.id === store.activeId) return;
    if (!window.confirm("Delete \"" + chat.title + "\"? You can't undo this.")) return;

    forgetOnServer(chat);
    store.chats = store.chats.filter(function (c) { return c.id !== chat.id; });
    if (chat.id === store.activeId) {
      var next = store.chats.filter(function (c) { return c.messages.length; })[0];
      if (next) {
        store.activeId = next.id;
      } else {
        newChat();
        return;
      }
    }
    saveChats();
    renderAll();
  }

  function openChat(id) {
    if (busy || id === store.activeId) {
      closeSidebar();
      return;
    }
    store.activeId = id;
    saveChats();
    renderAll();
    closeSidebar();
    input.focus();
  }

  function newChat() {
    if (busy) return;
    var current = activeChat();
    if (!current || current.messages.length) {
      var chat = makeChat();
      store.chats.unshift(chat);
      store.activeId = chat.id;
    }
    saveChats();
    renderAll();
    closeSidebar();
    input.focus();
  }

  // ---------- Mobile sidebar ----------

  function openSidebar() {
    app.classList.add("side-open");
    scrim.hidden = false;
  }

  function closeSidebar() {
    app.classList.remove("side-open");
    scrim.hidden = true;
  }

  // ---------- Welcome screen ----------

  function renderWelcome() {
    $("welcome-title").textContent = pick(WELCOME_TITLES);

    suggestionsEl.textContent = "";
    SUGGESTIONS.slice()
      .sort(function () { return Math.random() - 0.5; })
      .slice(0, 4)
      .forEach(function (s) {
        var btn = document.createElement("button");
        btn.type = "button";
        btn.className = "suggestion";

        var title = document.createElement("span");
        title.className = "suggestion-title";
        title.textContent = s[0];

        var sub = document.createElement("span");
        sub.className = "suggestion-sub";
        sub.textContent = s[1];

        btn.appendChild(title);
        btn.appendChild(sub);
        btn.addEventListener("click", function () {
          send(s[2]);
        });
        suggestionsEl.appendChild(btn);
      });
  }

  function loadSlangOfTheDay() {
    fetch("/api/slang-of-the-day")
      .then(function (res) { return res.json(); })
      .then(function (data) {
        var s = data && data.slang;
        if (!s) return;
        $("slang-term").textContent = s.term;
        $("slang-meaning").textContent = s.meaning.charAt(0).toUpperCase() + s.meaning.slice(1);
        $("slang-example").textContent = s.example ? "“" + s.example + "”" : "";
        $("slang-ask").onclick = function () {
          send("what does " + s.term + " mean?");
        };
        $("slang-card").hidden = false;
      })
      .catch(function () {
        // no slang card if the server can't send one
      });
  }

  // ---------- Messages ----------

  function renderMessage(msg, index, messages) {
    if (msg.role === "tip") return tipCard(msg);
    if (msg.role === "user") return userMessage(msg);
    return botMessage(msg, index === lastBotIndex(messages));
  }

  function userMessage(msg) {
    var row = document.createElement("div");
    row.className = "msg user";
    var text = document.createElement("div");
    text.className = "text";
    text.textContent = msg.text;   // textContent: never inject HTML
    row.appendChild(text);
    return row;
  }

  function tipCard(msg) {
    var row = document.createElement("div");
    row.className = "msg tip";

    var card = document.createElement("div");
    card.className = "tip-card";

    var title = document.createElement("p");
    title.className = "tip-title";
    title.textContent = msg.title;

    var better = document.createElement("p");
    better.className = "tip-better";
    better.textContent = "“" + msg.corrected + "”";

    card.appendChild(title);
    card.appendChild(better);
    (msg.tips || []).forEach(function (tip) {
      var why = document.createElement("p");
      why.className = "tip-why";
      why.textContent = tip;
      card.appendChild(why);
    });

    row.appendChild(card);
    return row;
  }

  function botShell() {
    var row = document.createElement("div");
    row.className = "msg bot";

    var avatar = document.createElement("div");
    avatar.className = "avatar";
    avatar.setAttribute("aria-hidden", "true");
    avatar.textContent = "C";

    var body = document.createElement("div");
    body.className = "body";

    row.appendChild(avatar);
    row.appendChild(body);
    return { row: row, body: body };
  }

  function botMessage(msg, isLast) {
    var shell = botShell();
    if (isLast) shell.row.classList.add("last");

    var text = document.createElement("div");
    text.className = "text" + (msg.error ? " error" : "");
    text.textContent = msg.text;
    shell.body.appendChild(text);

    if (!msg.error) shell.body.appendChild(actionBar(msg, isLast));
    return shell.row;
  }

  function actionButton(label, title, onClick) {
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "action";
    btn.textContent = label;
    btn.title = title;
    btn.setAttribute("aria-label", title);
    btn.addEventListener("click", onClick);
    return btn;
  }

  function actionBar(msg, isLast) {
    var bar = document.createElement("div");
    bar.className = "actions";

    bar.appendChild(actionButton("Copy", "Copy reply", function () {
      copyText(msg.text);
    }));

    var chatId = store.activeId;

    var laugh = actionButton("Haha", "Mark as funny", function () {
      msg.laughed = !msg.laughed;
      sendFeedback(chatId, msg, "funny", msg.laughed);
      if (msg.laughed && msg.bad) {
        msg.bad = false;
        sendFeedback(chatId, msg, "bad", false);
      }
      update();
      if (msg.laughed) toast("Glad that one landed");
    });

    var bad = actionButton("Bad reply", "Mark this reply as bad", function () {
      msg.bad = !msg.bad;
      sendFeedback(chatId, msg, "bad", msg.bad);
      if (msg.bad && msg.laughed) {
        msg.laughed = false;
        sendFeedback(chatId, msg, "funny", false);
      }
      update();
      if (msg.bad) toast(msg.shared ? "Thanks, this helps ChatBot learn" : "Got it");
    });

    function update() {
      laugh.setAttribute("aria-pressed", String(!!msg.laughed));
      bad.setAttribute("aria-pressed", String(!!msg.bad));
      saveChats();
    }

    laugh.setAttribute("aria-pressed", String(!!msg.laughed));
    bad.setAttribute("aria-pressed", String(!!msg.bad));
    bar.appendChild(laugh);
    bar.appendChild(bad);

    if (isLast) {
      bar.appendChild(actionButton("Try again", "Get a different reply", regenerate));
    }
    return bar;
  }

  function lastBotIndex(messages) {
    for (var i = messages.length - 1; i >= 0; i--) {
      if (messages[i].role === "bot") return i;
    }
    return -1;
  }

  function renderThread() {
    stopTyping();
    var chat = activeChat();
    threadEl.textContent = "";
    chat.messages.forEach(function (msg, i, all) {
      threadEl.appendChild(renderMessage(msg, i, all));
    });
    var empty = !chat.messages.length;
    if (empty && welcomeEl.hidden) renderWelcome();
    welcomeEl.hidden = !empty;
    scrollToBottom(false);
  }

  function renderAll() {
    renderThread();
    renderChatList();
    renderStats();
    document.title = activeChat().messages.length
      ? activeChat().title + " · ChatBot"
      : "ChatBot";
  }

  // Show a bot reply word by word, like it's typing
  function typeInto(el, text, done) {
    stopTyping();
    var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var words = text.split(/(\s+)/);
    if (reduce || words.length < 3) {
      el.textContent = text;
      done();
      return;
    }
    var i = 0;
    el.textContent = "";
    el.classList.add("caret");
    typingTimer = setInterval(function () {
      el.textContent += words[i++] + (words[i] || "");
      i++;
      keepPinned();
      if (i >= words.length) {
        stopTyping();
        el.classList.remove("caret");
        done();
      }
    }, 38);
  }

  function stopTyping() {
    if (typingTimer) {
      clearInterval(typingTimer);
      typingTimer = null;
    }
  }

  // ---------- Scrolling ----------

  function nearBottom() {
    return scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight < 120;
  }

  function scrollToBottom(smooth) {
    scroller.scrollTo({ top: scroller.scrollHeight, behavior: smooth ? "smooth" : "auto" });
  }

  var pinned = true;

  function keepPinned() {
    if (pinned) scrollToBottom(false);
  }

  scroller.addEventListener("scroll", function () {
    pinned = nearBottom();
    toBottomBtn.hidden = pinned;
  });

  toBottomBtn.addEventListener("click", function () {
    scrollToBottom(true);
  });

  // ---------- Talking to the server ----------

  // Last few completed (user, bot) pairs before message `end`, oldest first
  function historyPairs(messages, end) {
    var pairs = [];
    var user = null;
    messages.slice(0, end).forEach(function (msg) {
      if (msg.role === "user") {
        user = msg.text;
      } else if (msg.role === "tip" && user !== null) {
        user = msg.corrected;   // the model understands the fixed sentence better
      } else if (msg.role === "bot" && user !== null && !msg.error) {
        pairs.push([user, msg.text]);
        user = null;
      }
    });
    return pairs.slice(-HISTORY_PAIRS);
  }

  function askServer(message, history, coach, chat, retryOf) {
    var shared = shareOn === true;
    if (shared) chat.shared = true;   // so deleting the chat also deletes it on the server

    var request = fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message: message,
        history: history,
        coach: coach,
        share: shared,
        chat: chat.id,
        retry_of: retryOf || null
      })
    }).then(function (res) {
      return res.json().then(function (data) {
        if (!res.ok || !data.reply) throw new Error(data.error || "Server error");
        data.shared = shared;
        return data;
      });
    });
    return Promise.all([request, wait(MIN_THINK_MS)]).then(function (r) { return r[0]; });
  }

  // Tell the server how a shared reply went (used to pick training examples)
  function sendFeedback(chatId, msg, kind, on) {
    if (!msg.shared || !msg.id) return;
    fetch("/api/feedback", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id: msg.id, chat: chatId, kind: kind, on: on })
    }).catch(function () {
      // feedback is optional; never bother the user about it
    });
  }

  function forgetOnServer(chat) {
    if (!chat.shared) return;
    fetch("/api/forget", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ chat: chat.id })
    }).catch(function () {});
  }

  function wait(ms) {
    return new Promise(function (resolve) { setTimeout(resolve, ms); });
  }

  function showThinking() {
    var shell = botShell();
    shell.row.classList.add("pending");
    var thinking = document.createElement("div");
    thinking.className = "thinking";
    thinking.setAttribute("aria-label", "ChatBot is typing");
    var dots = document.createElement("span");
    dots.className = "dots";
    dots.setAttribute("aria-hidden", "true");
    dots.appendChild(document.createElement("span"));
    dots.appendChild(document.createElement("span"));
    dots.appendChild(document.createElement("span"));
    var label = document.createElement("span");
    label.textContent = pick(THINKING) + "…";
    thinking.appendChild(dots);
    thinking.appendChild(label);
    shell.body.appendChild(thinking);
    threadEl.appendChild(shell.row);
    return shell;
  }

  function setBusy(value) {
    busy = value;
    updateSendButton();
  }

  // Shows the reply in `chat` (the chat may have changed while waiting)
  function finishReply(chat, shell, data, error) {
    var msg = error
      ? { role: "bot", error: true, text: "I lost the connection. Is the ChatBot server still running?" }
      : { role: "bot", text: data.reply, id: data.id, shared: data.shared };

    chat.messages.push(msg);
    chat.updated = Date.now();
    saveChats();

    if (chat.id !== store.activeId) {
      setBusy(false);
      renderChatList();
      return;
    }

    // Swap the "thinking" row for the real message, then type it out
    var last = threadEl.querySelector(".msg.bot.last");
    if (last) {
      last.classList.remove("last");
      var oldRetry = last.querySelector(".actions .action:last-child");
      if (oldRetry && oldRetry.textContent.indexOf("Try again") !== -1) oldRetry.remove();
    }

    var row = botMessage(msg, true);
    var textEl = row.querySelector(".text");
    var bar = row.querySelector(".actions");
    if (bar) bar.hidden = true;
    shell.row.replaceWith(row);

    typeInto(textEl, msg.text, function () {
      if (bar) bar.hidden = false;
      setBusy(false);
      keepPinned();
    });
    renderChatList();
  }

  function send(text) {
    text = (text || "").trim();
    if (!text || busy) return;

    var chat = activeChat();
    var history = historyPairs(chat.messages, chat.messages.length);

    if (!chat.messages.length) chat.title = makeTitle(text);
    var userMsg = { role: "user", text: text };
    chat.messages.push(userMsg);
    chat.updated = Date.now();
    saveChats();
    markToday();
    if (SLANG_QUESTION.test(text)) bumpStat("slang");

    input.value = "";
    autoGrow();
    welcomeEl.hidden = true;
    threadEl.appendChild(userMessage(userMsg));
    renderChatList();
    document.title = chat.title + " · ChatBot";

    setBusy(true);
    var shell = showThinking();
    pinned = true;
    scrollToBottom(true);

    askServer(text, history, coachOn, chat, null)
      .then(function (data) {
        if (data.fix) {
          var tip = {
            role: "tip",
            title: pick(TIP_TITLES),
            corrected: data.fix.corrected,
            tips: data.fix.tips
          };
          chat.messages.push(tip);
          bumpStat("fixes");
          if (chat.id === store.activeId) threadEl.insertBefore(tipCard(tip), shell.row);
        }
        finishReply(chat, shell, data, false);
      })
      .catch(function () {
        finishReply(chat, shell, null, true);
      })
      .finally(function () {
        input.focus();
      });
  }

  // Replace the last bot reply with a new one
  function regenerate() {
    if (busy) return;
    var chat = activeChat();
    var botIndex = lastBotIndex(chat.messages);
    if (botIndex < 0) return;

    var userIndex = botIndex - 1;
    while (userIndex >= 0 && chat.messages[userIndex].role !== "user") userIndex--;
    if (userIndex < 0) return;

    // Ask with the corrected sentence if the coach fixed it
    var question = chat.messages[userIndex].text;
    var tip = chat.messages[userIndex + 1];
    if (tip && tip.role === "tip") question = tip.corrected;

    var history = historyPairs(chat.messages, userIndex);
    var oldMsg = chat.messages[botIndex];
    var oldReply = oldMsg.text;
    // The server links the new reply to the rejected one (a training signal)
    var retryOf = oldMsg.shared ? oldMsg.id : null;
    chat.messages.splice(botIndex, 1);
    saveChats();
    renderThread();

    setBusy(true);
    var shell = showThinking();
    pinned = true;
    scrollToBottom(true);

    // The small model often repeats itself: ask up to 3 times for something new
    function ask(triesLeft) {
      return askServer(question, history, false, chat, retryOf).then(function (data) {
        return data.reply === oldReply && triesLeft > 1 ? ask(triesLeft - 1) : data;
      });
    }

    ask(3)
      .then(function (data) {
        finishReply(chat, shell, data, false);
      })
      .catch(function () {
        finishReply(chat, shell, null, true);
      });
  }

  // ---------- Small helpers ----------

  var toastTimer = null;

  function toast(text) {
    toastEl.textContent = text;
    toastEl.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { toastEl.hidden = true; }, 1800);
  }

  function copyText(text) {
    var done = function () { toast("Copied"); };
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(done, function () { fallbackCopy(text, done); });
    } else {
      fallbackCopy(text, done);
    }
  }

  function fallbackCopy(text, done) {
    var area = document.createElement("textarea");
    area.value = text;
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    try {
      document.execCommand("copy");
      done();
    } catch (e) {
      toast("Couldn't copy that");
    }
    area.remove();
  }

  // ---------- Composer ----------

  function updateSendButton() {
    sendBtn.disabled = busy || !input.value.trim();
  }

  function autoGrow() {
    input.style.height = "auto";
    input.style.height = Math.min(input.scrollHeight, 200) + "px";
    input.style.overflowY = input.scrollHeight > 200 ? "auto" : "hidden";

    var left = input.maxLength - input.value.length;
    counterEl.hidden = left > 60;
    counterEl.textContent = left + " left";
    updateSendButton();
  }

  form.addEventListener("submit", function (e) {
    e.preventDefault();
    send(input.value);
  });

  input.addEventListener("keydown", function (e) {
    // Enter sends; Shift+Enter makes a new line
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      send(input.value);
    }
  });

  input.addEventListener("input", autoGrow);

  function renderCoach() {
    coachBtn.setAttribute("aria-pressed", String(coachOn));
    coachBtn.title = coachOn
      ? "English coach is on. I'll point out mistakes."
      : "English coach is off";
  }

  coachBtn.addEventListener("click", function () {
    coachOn = !coachOn;
    setItem(COACH_KEY, coachOn ? "on" : "off");
    renderCoach();
    toast(coachOn ? "Coach is on. I'll point out mistakes." : "Coach is off");
  });

  // "what does ___ mean?" with the cursor in the gap
  $("slang-tool").addEventListener("click", function () {
    input.value = "what does  mean?";
    autoGrow();
    input.focus();
    input.setSelectionRange(10, 10);
  });

  $("roast-tool").addEventListener("click", function () {
    send("Roast me");
  });

  // ---------- Theme ----------

  var THEMES = ["auto", "light", "dark"];
  var THEME_NAMES = { auto: "Theme: Auto", light: "Theme: Light", dark: "Theme: Dark" };

  function currentTheme() {
    var t = getItem(THEME_KEY);
    return THEMES.indexOf(t) === -1 ? "auto" : t;
  }

  function applyTheme(theme) {
    if (theme === "auto") delete document.documentElement.dataset.theme;
    else document.documentElement.dataset.theme = theme;
    $("theme-label").textContent = THEME_NAMES[theme];
  }

  // ---------- Sharing chats for training ----------

  function renderShare() {
    $("share-label").textContent = "Share chats: " + (shareOn ? "On" : "Off");
    $("share-btn").setAttribute("aria-pressed", String(shareOn));
    $("consent").hidden = shareSetting === "on" || shareSetting === "off";
  }

  function setShare(on) {
    shareOn = on;
    shareSetting = on ? "on" : "off";
    setItem(SHARE_KEY, shareSetting);
    renderShare();
  }

  $("consent-yes").addEventListener("click", function () {
    setShare(true);
    toast("Thanks. You can turn this off in the sidebar.");
    input.focus();
  });

  $("consent-no").addEventListener("click", function () {
    setShare(false);
    input.focus();
  });

  $("share-btn").addEventListener("click", function () {
    setShare(!shareOn);
    toast(shareOn
      ? "Sharing is on. New messages help train ChatBot."
      : "Sharing is off. New messages stay in this browser.");
  });

  $("theme-btn").addEventListener("click", function () {
    var next = THEMES[(THEMES.indexOf(currentTheme()) + 1) % THEMES.length];
    setItem(THEME_KEY, next);
    applyTheme(next);
  });

  // ---------- Other controls ----------

  $("new-chat").addEventListener("click", newChat);
  $("topbar-new").addEventListener("click", newChat);
  $("open-side").addEventListener("click", openSidebar);
  $("close-side").addEventListener("click", closeSidebar);
  scrim.addEventListener("click", closeSidebar);
  searchEl.addEventListener("input", renderChatList);

  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") closeSidebar();
    // Ctrl/Cmd + Shift + O: new chat
    if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === "o") {
      e.preventDefault();
      newChat();
    }
  });

  // Keep tabs in sync when the chat is open twice
  window.addEventListener("storage", function (e) {
    if (e.key === CHATS_KEY && !busy) {
      store = loadChats();
      renderAll();
    }
  });

  // ---------- Start ----------

  if (getItem(OLD_KEY) !== null) {
    saveChats();
    try { localStorage.removeItem(OLD_KEY); } catch (e) {}
  }

  applyTheme(currentTheme());
  renderCoach();
  renderShare();
  renderAll();
  loadSlangOfTheDay();
  autoGrow();
  input.focus();
})();
