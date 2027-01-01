// Hadir Chat on the ERPNext website: start Hadir's chat window with what the page knows (the same browser side as the
// WordPress plugin). Nothing runs without the server's page data (the chat is off, unpaired, or this page is left out).
(function () {
	"use strict";
	if (window.location.pathname.indexOf("/app") === 0) {
		return; // the desk, not the website
	}
	fetch(
		"/api/method/hadir_erpnext.website.page_data?path=" +
			encodeURIComponent(window.location.pathname) +
			"&_=" +
			Date.now(),
		{
			credentials: "same-origin",
			cache: "no-store",
			headers: { Accept: "application/json" },
		}
	)
		.then(function (r) {
			return r.ok ? r.json() : null;
		})
		.then(function (r) {
			start(r && r.message);
		})
		.catch(function () {});
	// Contract v6: signed out, or someone else on this browser, the chat identity is reset first.
	var SIGNED = "hadir_chat_identity";
	function remembered() {
		try {
			return window.localStorage.getItem(SIGNED) || "";
		} catch (error) {
			return "";
		}
	}
	function remember(identifier) {
		try {
			if (identifier) {
				window.localStorage.setItem(SIGNED, identifier);
			} else {
				window.localStorage.removeItem(SIGNED);
			}
		} catch (error) {
			// Private mode: asked again on each page anyway.
		}
	}
	function apply(hadir, user) {
		var before = remembered();
		var now = user && user.identifier && user.identifier_hash ? user.identifier : "";
		if (before && before !== now && typeof hadir.reset === "function") {
			hadir.reset();
		}
		if (now) {
			hadir.setUser(now, {
				name: user.name,
				email: user.email || undefined,
				identifier_hash: user.identifier_hash,
			});
		}
		remember(now);
	}
	function start(config) {
		if (!config || !config.websiteToken || String(config.baseUrl).indexOf("https://") !== 0) {
			return;
		}
		if (
			!config.showOnMobile &&
			window.matchMedia &&
			window.matchMedia("(max-width: 767px)").matches
		) {
			return;
		}
		window.hadirSettings = Object.assign({}, window.hadirSettings, {
			locale: config.locale,
			position: config.dir === "rtl" ? "left" : "right",
		});
		window.addEventListener("hadir:ready", function () {
			var hadir = window.$hadir;
			if (!hadir) {
				return;
			}
			apply(hadir, config.user);
			var attrs = {
				page_url: window.location.href,
				page_title: document.title,
				source: config.source || "erpnext",
			};
			var ctx = config.context || {};
			["product_id", "product_name"].forEach(function (key) {
				if (ctx[key]) {
					attrs[key] = ctx[key];
				}
			});
			hadir.setConversationCustomAttributes(attrs);
		});
		var script = document.createElement("script");
		script.src = config.baseUrl + config.sdkPath;
		script.defer = true;
		script.async = true;
		script.onload = function () {
			if (window.hadirSDK) {
				window.hadirSDK.run({
					websiteToken: config.websiteToken,
					baseUrl: config.baseUrl,
				});
			}
		};
		document.body.appendChild(script);
	}
})();
