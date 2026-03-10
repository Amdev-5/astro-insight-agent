(function () {
  "use strict";

  const refs = {
    apiBaseUrl: document.getElementById("apiBaseUrl"),
    sessionId: document.getElementById("sessionId"),
    name: document.getElementById("name"),
    birthDate: document.getElementById("birthDate"),
    birthTime: document.getElementById("birthTime"),
    birthPlace: document.getElementById("birthPlace"),
    language: document.getElementById("language"),
    healthBtn: document.getElementById("healthBtn"),
    clearBtn: document.getElementById("clearBtn"),
    healthOut: document.getElementById("healthOut"),
    chatWindow: document.getElementById("chatWindow"),
    messageInput: document.getElementById("messageInput"),
    sendBtn: document.getElementById("sendBtn"),
    metaOut: document.getElementById("metaOut"),
    reportEmail: document.getElementById("reportEmail"),
    reportBtn: document.getElementById("reportBtn"),
    reportOut: document.getElementById("reportOut"),
  };

  const state = {
    messages: [],
    sending: false,
  };

  function normalizeBaseUrl() {
    const raw = (refs.apiBaseUrl.value || "").trim();
    if (!raw) {
      return window.location.origin;
    }
    return raw.replace(/\/+$/, "");
  }

  function buildSessionId() {
    return "ui-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 8);
  }

  function ensureSessionId() {
    let sid = (refs.sessionId.value || "").trim();
    if (!sid) {
      sid = buildSessionId();
      refs.sessionId.value = sid;
    }
    return sid;
  }

  function getProfile() {
    const name = (refs.name.value || "").trim();
    const birthDate = (refs.birthDate.value || "").trim();
    if (!name || !birthDate) {
      throw new Error("Name and birth date are required.");
    }

    const profile = {
      name: name,
      birth_date: birthDate,
      preferred_language: (refs.language.value || "en").trim() || "en",
    };

    const birthTime = (refs.birthTime.value || "").trim();
    if (birthTime) {
      profile.birth_time = birthTime;
    }
    const birthPlace = (refs.birthPlace.value || "").trim();
    if (birthPlace) {
      profile.birth_place = birthPlace;
    }
    return profile;
  }

  async function callApi(method, path, body, queryParams) {
    const base = normalizeBaseUrl();
    let url = base + path;
    if (queryParams) {
      const params = new URLSearchParams(queryParams);
      url += "?" + params.toString();
    }

    const res = await fetch(url, {
      method: method,
      headers: { "Content-Type": "application/json" },
      body: body ? JSON.stringify(body) : undefined,
    });

    let payload = {};
    const text = await res.text();
    if (text) {
      try {
        payload = JSON.parse(text);
      } catch (e) {
        payload = { raw: text };
      }
    }

    if (!res.ok) {
      const detail = payload && payload.detail ? payload.detail : JSON.stringify(payload);
      throw new Error(method + " " + path + " failed (" + res.status + "): " + detail);
    }
    return payload;
  }

  function setStatus(target, text, warn) {
    target.textContent = text;
    if (warn) {
      target.classList.add("warn");
    } else {
      target.classList.remove("warn");
    }
  }

  function renderMessages() {
    refs.chatWindow.innerHTML = "";
    if (!state.messages.length) {
      const empty = document.createElement("p");
      empty.className = "empty-chat";
      empty.textContent = "No messages yet. Start with a quick hi.";
      refs.chatWindow.appendChild(empty);
      return;
    }

    state.messages.forEach(function (m) {
      const bubble = document.createElement("div");
      bubble.className = "message " + (m.role === "user" ? "user" : "assistant");
      bubble.textContent = m.content || "";
      refs.chatWindow.appendChild(bubble);
    });
    refs.chatWindow.scrollTop = refs.chatWindow.scrollHeight;
  }

  function appendMessage(role, content) {
    state.messages.push({ role: role, content: content });
    renderMessages();
  }

  function setSending(flag) {
    state.sending = flag;
    refs.sendBtn.disabled = flag;
    refs.reportBtn.disabled = flag;
  }

  async function sendMessage() {
    if (state.sending) {
      return;
    }

    const text = (refs.messageInput.value || "").trim();
    if (!text) {
      return;
    }

    try {
      const sessionId = ensureSessionId();
      const profile = getProfile();
      appendMessage("user", text);
      refs.messageInput.value = "";
      setSending(true);
      setStatus(refs.metaOut, "Sending message...", false);

      const start = performance.now();
      const payload = await callApi("POST", "/chat", {
        session_id: sessionId,
        message: text,
        user_profile: profile,
      });
      const latency = Math.round(performance.now() - start);

      appendMessage("assistant", payload.response || "");
      setStatus(
        refs.metaOut,
        JSON.stringify(
          {
            session_id: sessionId,
            intent_detected: payload.intent_detected,
            retrieval_used: payload.retrieval_used,
            context_used: payload.context_used || [],
            turn_number: payload.turn_number,
            latency_ms: latency,
          },
          null,
          2
        ),
        false
      );
    } catch (err) {
      appendMessage("assistant", "Error: " + err.message);
      setStatus(refs.metaOut, "Send failed: " + err.message, true);
    } finally {
      setSending(false);
    }
  }

  async function healthCheck() {
    try {
      setStatus(refs.healthOut, "Checking health...", false);
      const payload = await callApi("GET", "/health");
      setStatus(refs.healthOut, JSON.stringify(payload, null, 2), false);
    } catch (err) {
      setStatus(refs.healthOut, "Health check failed: " + err.message, true);
    }
  }

  async function clearSession() {
    const sessionId = (refs.sessionId.value || "").trim();
    if (!sessionId) {
      setStatus(refs.healthOut, "No session ID to clear.", true);
      return;
    }
    try {
      await callApi("DELETE", "/session/" + encodeURIComponent(sessionId));
      state.messages = [];
      renderMessages();
      setStatus(refs.metaOut, "Session cleared.", false);
      setStatus(refs.healthOut, "Session " + sessionId + " cleared.", false);
    } catch (err) {
      setStatus(refs.healthOut, "Clear failed: " + err.message, true);
    }
  }

  async function sendReport() {
    const sessionId = (refs.sessionId.value || "").trim();
    const email = (refs.reportEmail.value || "").trim();
    if (!sessionId) {
      setStatus(refs.reportOut, "Session ID is required for report.", true);
      return;
    }
    if (!email) {
      setStatus(refs.reportOut, "Recipient email is required.", true);
      return;
    }

    try {
      refs.reportBtn.disabled = true;
      setStatus(refs.reportOut, "Sending report...", false);
      const report = await callApi("POST", "/report/" + encodeURIComponent(sessionId), null, { email: email });
      const analytics = await callApi("GET", "/analytics/" + encodeURIComponent(sessionId));
      setStatus(
        refs.reportOut,
        "Report response:\n" +
          JSON.stringify(report, null, 2) +
          "\n\nSession analytics:\n" +
          JSON.stringify(analytics, null, 2),
        false
      );
    } catch (err) {
      setStatus(refs.reportOut, "Report failed: " + err.message, true);
    } finally {
      refs.reportBtn.disabled = false;
    }
  }

  refs.sendBtn.addEventListener("click", sendMessage);
  refs.healthBtn.addEventListener("click", healthCheck);
  refs.clearBtn.addEventListener("click", clearSession);
  refs.reportBtn.addEventListener("click", sendReport);
  refs.messageInput.addEventListener("keydown", function (evt) {
    if (evt.key === "Enter" && !evt.shiftKey) {
      evt.preventDefault();
      sendMessage();
    }
  });

  refs.apiBaseUrl.value = window.location.origin;
  renderMessages();
})();
