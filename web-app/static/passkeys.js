(() => {
  const dialog = document.querySelector("[data-auth-dialog]");
  if (!dialog) return;

  const bootstrapGrant = location.pathname === "/zh/"
    ? new URLSearchParams(location.hash.slice(1)).get("enroll") : null;
  if (bootstrapGrant !== null) {
    history.replaceState(history.state, "", location.pathname + location.search);
  }

  const command = document.querySelector("[data-site-command]");
  const commandInput = command?.querySelector("input");
  const brand = document.querySelector(".site-nav-brand");
  const menuToggle = document.querySelector(".site-nav-toggle");
  const mobileMenu = document.querySelector("[data-site-nav-menu]");
  const settings = document.querySelector("[data-site-settings]");
  const status = dialog.querySelector("[data-auth-status]");
  const enroll = dialog.querySelector("[data-auth-enroll]");
  const keyList = dialog.querySelector("[data-auth-keys]");
  const views = dialog.querySelectorAll("[data-auth-view]");
  const dismiss = dialog.querySelector("[data-auth-dismiss]");
  const retry = dialog.querySelector("[data-auth-retry]");
  const retryLabel = retry.textContent;
  let grant = bootstrapGrant;
  let creationOptions;
  let session = { authenticated: false, keys: [] };
  let working = false;
  let revealedLogin;

  async function request(path, body) {
    const response = await fetch("/auth/" + path, {
      cache: "no-store",
      ...(body === undefined
        ? {}
        : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
    });
    if (!response.ok) {
      const { error } = await response.json().catch(() => ({}));
      const failure = new Error(error || "request_failed");
      failure.status = response.status;
      throw failure;
    }
    return response.json();
  }

  function renderSession() {
    document.querySelectorAll("[data-auth-actions]").forEach((actions) => {
      const login = actions.querySelector("[data-auth-login]");
      const revealed = login === revealedLogin && !session.authenticated;
      login.hidden = !revealed;
      actions.querySelector("[data-auth-manage]").hidden = !session.authenticated;
      actions.querySelector("[data-auth-logout]").hidden = !session.authenticated;
      actions.hidden = !session.authenticated && !revealed;
    });
    document.querySelectorAll("[data-note-actions]").forEach((row) => { row.hidden = !session.authenticated; });
  }

  async function refreshSession() {
    session = await request("session");
    renderSession();
    // For the page's other scripts, whichever of them runs first.
    document.documentElement.toggleAttribute("data-owner", session.authenticated);
    document.dispatchEvent(new Event("owner-session"));
  }

  // Ask the server before a sign-in prompt: this page may predate a sign-in elsewhere
  // or an expired session. If it cannot answer, the sign-in attempt reports the failure.
  function checkSignedIn() {
    return refreshSession().then(() => session.authenticated, () => false);
  }

  function showStatus(message) {
    status.textContent = message;
    status.hidden = !message;
  }

  function showView(name) {
    views.forEach((view) => {
      view.hidden = view.dataset.authView !== name;
      if (!view.hidden) {
        dialog.querySelector("h2").textContent = view.dataset.title;
      }
    });
    showStatus("");
    if (!dialog.open) dialog.showModal();
    const activeView = dialog.querySelector("[data-auth-view]:not([hidden])");
    (activeView.querySelector("input, button:not([hidden])") || dismiss).focus();
  }

  async function run(action, onError) {
    if (working) return;
    working = true;
    dialog.dataset.busy = "";
    showStatus(dialog.dataset.working);
    try {
      await action();
    } catch (error) {
      let message = dialog.dataset.error;
      if (error.name === "NotAllowedError") message = dialog.dataset.cancelled;
      if (error.message === "unavailable") message = dialog.dataset.unavailable;
      if (onError) message = onError(error) || message;
      showStatus(message);
    } finally {
      working = false;
      delete dialog.dataset.busy;
    }
  }

  // WebAuthn exchanges binary values with the browser. Older browsers lack the
  // native JSON converters, but the options this application uses are the same.
  const decode = (value) => Uint8Array.from(atob(value.replace(/-/g, "+").replace(/_/g, "/")), (char) => char.charCodeAt(0));
  const encode = (value) => btoa(Array.from(new Uint8Array(value), (byte) => String.fromCharCode(byte)).join(""))
    .replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");

  async function credentialFor(options, registration = false) {
    if (!window.PublicKeyCredential || !navigator.credentials) throw new Error("unavailable");
    const parse = registration
      ? PublicKeyCredential.parseCreationOptionsFromJSON
      : PublicKeyCredential.parseRequestOptionsFromJSON;
    let publicKey;
    if (parse) {
      publicKey = parse.call(PublicKeyCredential, options);
    } else {
      publicKey = { ...options, challenge: decode(options.challenge) };
      const list = registration ? "excludeCredentials" : "allowCredentials";
      if (options[list]) {
        publicKey[list] = options[list].map((item) => ({ ...item, id: decode(item.id) }));
      }
      if (registration) publicKey.user = { ...options.user, id: decode(options.user.id) };
    }

    const credential = registration
      ? await navigator.credentials.create({ publicKey })
      : await navigator.credentials.get({ publicKey });
    if (!credential) throw new DOMException("", "NotAllowedError");
    if (credential.toJSON) return credential.toJSON();

    const { response } = credential;
    const fields = registration ? ["attestationObject"] : ["authenticatorData", "signature", "userHandle"];
    const encoded = { clientDataJSON: encode(response.clientDataJSON) };
    fields.forEach((field) => {
      if (response[field] != null) encoded[field] = encode(response[field]);
    });
    if (registration && response.getTransports) encoded.transports = response.getTransports();
    return {
      id: credential.id,
      rawId: encode(credential.rawId),
      type: credential.type,
      authenticatorAttachment: credential.authenticatorAttachment ?? null,
      clientExtensionResults: credential.getClientExtensionResults(),
      response: encoded,
    };
  }

  async function assertIdentity(purpose, id) {
    const options = await request("assert/options", { purpose, id });
    const credential = await credentialFor(options);
    return request("assert/finish", { credential });
  }

  // After a fresh enrollment the login view offers to sign in rather than to retry.
  function showLoginAction(label = retryLabel) {
    retry.textContent = label;
    retry.hidden = false;
  }

  // The device's own prompt says what to do, so the dialog opens only to explain a failure.
  function login() {
    if (working) return;
    dialog.close();
    run(async () => {
      await assertIdentity("login");
      location.reload();
      // Stay busy until the reload replaces the page.
      await new Promise(() => {});
    }, (error) => {
      // Cancelled or timed out, which browsers do not tell apart: the way in is still there.
      if (error.name === "NotAllowedError") return;
      showLoginAction();
      // Retrying cannot help a browser without passkeys.
      if (error.message === "unavailable") retry.hidden = true;
      showView("login");
    });
  }

  function actionButton(label) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = label;
    return button;
  }

  function renderKeys() {
    dialog.querySelector("[data-auth-temporary]").hidden = !session.temporary;
    const formatter = new Intl.DateTimeFormat(document.documentElement.lang, { dateStyle: "medium" });
    const { deleteLabel, confirmDelete, cancelLabel } = dialog.dataset;
    keyList.replaceChildren(...session.keys.map((key) => {
      const row = document.createElement("li");
      const details = document.createElement("div");
      const name = document.createElement("span");
      const time = document.createElement("time");
      const date = new Date(key.created * 1000);
      details.className = "passkeys-key";
      name.className = "passkeys-key-name";
      name.textContent = key.name;
      time.dateTime = date.toISOString();
      time.textContent = formatter.format(date);
      details.append(name, time);
      row.append(details);
      if (session.keys.length > 1) {
        // Removal asks once more in place: the first press turns the button into its confirmation.
        const actions = document.createElement("div");
        const cancel = actionButton(cancelLabel);
        const remove = actionButton(deleteLabel);
        actions.className = "passkeys-key-actions";
        const confirming = (on) => {
          cancel.hidden = !on;
          remove.toggleAttribute("data-confirming", on);
          remove.textContent = on ? confirmDelete : deleteLabel;
          remove.setAttribute("aria-label", `${remove.textContent} ${key.name}`);
        };
        row.resetConfirm = () => confirming(false);
        confirming(false);
        cancel.addEventListener("click", () => {
          confirming(false);
          remove.focus();
        });
        remove.addEventListener("click", () => {
          if (working) return;
          if (!remove.hasAttribute("data-confirming")) {
            keyList.querySelectorAll("li").forEach((other) => other.resetConfirm?.());
            confirming(true);
            return;
          }
          run(async () => {
            await assertIdentity("delete", key.id);
            await refreshSession();
            if (session.authenticated) {
              renderKeys();
              showView("manage");
            } else {
              dialog.close();
            }
          });
        });
        actions.append(cancel, remove);
        row.append(actions);
      }
      return row;
    }));
  }

  function manage() {
    if (working) return;
    showView("manage");
    run(async () => {
      await refreshSession();
      if (!session.authenticated) {
        showLoginAction(dialog.dataset.signInLabel);
        showView("login");
        return;
      }
      renderKeys();
      showStatus("");
    });
  }

  function signOut() {
    if (working) return;
    run(async () => {
      await request("logout", {});
      // Unsaved notes must not stay behind on what may be someone else's computer. The
      // mark comes first: it keeps editors, here and in other tabs, from writing again.
      localStorage.setItem("signed-out", Date.now());
      Object.keys(localStorage).filter((key) => key.startsWith("note-draft:"))
        .forEach((key) => localStorage.removeItem(key));
      location.reload();
    }, () => { showView("manage"); });
  }

  // Signing out in one tab leaves nothing of the owner's on screen in the others.
  window.addEventListener("storage", (event) => {
    if (event.key === "signed-out") location.reload();
  });

  retry.addEventListener("click", login);
  // The note editor asks for this when the session ends during an edit.
  document.addEventListener("owner-sign-in", login);
  dismiss.addEventListener("click", () => {
    if (!working) dialog.close();
  });
  dialog.addEventListener("cancel", (event) => {
    if (working) event.preventDefault();
  });
  dialog.addEventListener("close", () => {
    grant = null;
    creationOptions = null;
    enroll.reset();
    enroll.elements.name.readOnly = false;
    keyList.replaceChildren();
    showStatus("");
  });
  dialog.querySelector("[data-auth-add]").addEventListener("click", () => {
    run(async () => {
      const result = await assertIdentity("add");
      grant = result.grant;
      creationOptions = null;
      enroll.reset();
      enroll.elements.name.readOnly = false;
      showView("enroll");
    });
  });

  enroll.addEventListener("submit", (event) => {
    event.preventDefault();
    if (working) return;
    const name = enroll.elements.name.value.trim();
    if (!name || (!grant && !creationOptions)) {
      showStatus(name ? dialog.dataset.registrationExpired : dialog.dataset.error);
      return;
    }
    run(async () => {
      if (!creationOptions) {
        creationOptions = await request("register/options", { grant, name });
        grant = null;
        enroll.elements.name.readOnly = true;
      }
      const credential = await credentialFor(creationOptions, true);
      creationOptions = null;
      await request("register/finish", { credential });
      await refreshSession();
      if (session.authenticated) {
        renderKeys();
        showView("manage");
      } else {
        showLoginAction(dialog.dataset.signInLabel);
        showView("login");
        showStatus(dialog.dataset.enrolled);
      }
    }, (error) => {
      if (!creationOptions && session.authenticated) showView("manage");
      if (!session.authenticated && (error.status === 403 || (!creationOptions && !grant))) {
        grant = null;
        return dialog.dataset.registrationExpired;
      }
    });
  });

  document.querySelectorAll("[data-auth-login]").forEach((button) => button.addEventListener("click", async () => {
    // Already signed in, the row has just swapped to its other actions, which is the answer.
    if (await checkSignedIn()) button.parentElement.querySelector("[data-auth-manage]").focus();
    else if (!dialog.open) login();
  }));
  document.querySelectorAll("[data-auth-manage]").forEach((button) => button.addEventListener("click", manage));
  document.querySelectorAll("[data-auth-logout]").forEach((button) => button.addEventListener("click", signOut));

  if (command) {
    const commandStatus = command.querySelector("[data-command-status]");
    const commandGhost = command.querySelector("[data-command-ghost]");
    const commandName = () => commandInput.value.trim().replace(/^\//, "").toLowerCase();
    const noteCommands = document.querySelector("[data-note-editor]") ? ["edit", "delete"] : [];
    const commands = ["login", ...noteCommands, "exit"];
    // Only these are suggested. The others still answer, as this page may not know of a
    // sign-in yet.
    const usable = () => (session.authenticated ? [...noteCommands, "exit"] : ["login"]);
    const renderCommand = () => {
      commandInput.style.setProperty("--typed", commandInput.value.length);
      // Once only one command goes on from what is typed, its rest shows in muted text.
      const name = commandName();
      const matches = name && !/\s$/.test(commandInput.value) ? usable().filter((one) => one.startsWith(name)) : [];
      commandGhost.textContent = matches.length === 1 ? matches[0].slice(name.length) : "";
    };
    const showHint = () => {
      commandStatus.textContent = dialog.dataset.commandHint.replace("{commands}", usable().map((one) => `/${one}`).join(" "));
    };
    // What is already typed or hinted follows the server's answer.
    document.addEventListener("owner-session", () => {
      renderCommand();
      if (commandStatus.textContent && !commands.includes(commandName())) showHint();
    });
    // Closing returns focus to wherever the slash was pressed; from the page itself, nothing is focused.
    let returnFocus = null;
    const closeCommand = (restoreFocus = false) => {
      command.hidden = true;
      brand.hidden = false;
      commandStatus.textContent = "";
      if (restoreFocus && returnFocus?.isConnected) returnFocus.focus();
      else if (restoreFocus) commandInput.blur();
    };
    const editable = (target) => target.isContentEditable || Boolean(target.closest("input, textarea, select"));
    const desktop = matchMedia("(min-width: 769px)");
    document.addEventListener("keydown", (event) => {
      if (event.isComposing || dialog.open) return;
      if (event.key === "Escape" && !command.hidden) {
        closeCommand(true);
      }
      if (event.key !== "/" || event.repeat || event.altKey || event.ctrlKey || event.metaKey
        || event.defaultPrevented || editable(event.target) || !desktop.matches
        // An edit is left first, so that no command can lose or delete what is being written.
        || document.documentElement.matches(".is-editing, .is-opening-editor")) return;
      event.preventDefault();
      returnFocus = document.activeElement === document.body ? null : document.activeElement;
      brand.hidden = true;
      command.hidden = false;
      commandInput.value = "";
      renderCommand();
      commandInput.focus();
    });
    desktop.addEventListener("change", () => {
      if (!desktop.matches && !command.hidden) closeCommand();
    });
    document.addEventListener("pointerdown", (event) => {
      if (!command.hidden && !command.contains(event.target)) closeCommand();
    });
    commandInput.addEventListener("input", () => {
      commandStatus.textContent = "";
      renderCommand();
    });
    commandInput.addEventListener("keydown", (event) => {
      // As in a terminal, Tab never leaves the line; Escape does.
      if (event.key !== "Tab") return;
      event.preventDefault();
      commandInput.value += commandGhost.textContent;
      renderCommand();
    });
    // The field is only as wide as its text, so a press anywhere on the line keeps typing there.
    command.addEventListener("mousedown", (event) => {
      if (event.target === commandInput) return;
      event.preventDefault();
      commandInput.focus();
    });
    command.addEventListener("focusout", (event) => {
      if (event.relatedTarget && !command.contains(event.relatedTarget)) closeCommand();
    });
    command.addEventListener("submit", async (event) => {
      event.preventDefault();
      // Only a whole command runs, so that none is taken for another.
      const name = commandName();
      if (!commands.includes(name)) {
        showHint();
        return;
      }
      if (name === "exit") {
        // Without asking whether anyone is signed in: a failed answer must not pass for "no".
        closeCommand(true);
        signOut();
        return;
      }
      const typed = commandInput.value;
      const signedIn = await checkSignedIn();
      if (command.hidden || dialog.open || commandInput.value !== typed) return;
      if (noteCommands.includes(name)) {
        if (!signedIn) {
          commandStatus.textContent = dialog.dataset.signInFirst;
          return;
        }
        closeCommand(true);
        document.dispatchEvent(new Event(`note-${name}`));
        return;
      }
      if (signedIn) {
        commandStatus.textContent = dialog.dataset.signedIn;
        return;
      }
      closeCommand(true);
      login();
    });
  }

  function holdToReveal(toggle, disclosure, open, touchOnly = false) {
    const button = disclosure.querySelector("[data-auth-login]");
    let holdTimer;
    let suppressClick = false;
    let start;
    // Opens on the account row as last known, then corrects it once the server answers.
    const reveal = () => {
      revealedLogin = button;
      open();
      renderSession();
      refreshSession().catch(() => {});
    };
    toggle.dataset.authHold = "";
    toggle.addEventListener("pointerdown", (event) => {
      suppressClick = false;
      if (!event.isPrimary || event.button !== 0
        || (touchOnly && event.pointerType !== "touch")) return;
      start = [event.clientX, event.clientY];
      holdTimer = setTimeout(() => {
        suppressClick = true;
        reveal();
      }, 550);
    });
    const cancelHold = () => {
      clearTimeout(holdTimer);
      start = null;
    };
    toggle.addEventListener("pointermove", (event) => {
      if (start && Math.hypot(event.clientX - start[0], event.clientY - start[1]) > 10) cancelHold();
    });
    ["pointerup", "pointerleave", "pointercancel"].forEach((type) => {
      toggle.addEventListener(type, cancelHold);
    });
    toggle.addEventListener("contextmenu", (event) => {
      if (start || suppressClick) event.preventDefault();
    });
    toggle.addEventListener("click", (event) => {
      if (suppressClick && event.detail > 0) {
        suppressClick = false;
        event.preventDefault();
        event.stopImmediatePropagation();
        return;
      }
      revealedLogin = null;
      renderSession();
    }, true);
    if (!touchOnly) {
      toggle.addEventListener("keydown", (event) => {
        if (event.key === "Enter" && event.shiftKey) {
          event.preventDefault();
          reveal();
          button.parentElement.querySelector("button:not([hidden])").focus();
        }
      });
    }
  }

  if (mobileMenu) {
    const panel = document.getElementById(menuToggle.getAttribute("aria-controls"));
    holdToReveal(menuToggle, mobileMenu, () => {
      panel.hidden = false;
      menuToggle.setAttribute("aria-expanded", "true");
    });
  }
  if (settings) {
    holdToReveal(settings.querySelector("summary"), settings, () => { settings.open = true; }, true);
  }

  if (bootstrapGrant !== null) showView("enroll");
  refreshSession().catch(() => {});
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) refreshSession().catch(() => {});
  });
})();
