/* Contest Management System
 * Copyright © 2012-2014 Stefano Maggiolo <s.maggiolo@gmail.com>
 * Copyright © 2012-2014 Luca Wehrstedt <luca.wehrstedt@gmail.com>
 * Copyright © 2013 Fabian Gundlach <320pointsguy@gmail.com>
 * Copyright © 2014 Artem Iglikov <artem.iglikov@gmail.com>
 * Copyright © 2018 Gregor Eesmaa <gregoreesmaa1@gmail.com>
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with this program. If not, see <http://www.gnu.org/licenses/>.
 */

"use strict";

/* global cmsrpc_request */

/**
 * Utility functions needed by AWS front-end.
 */

var CMS = CMS || {};

CMS.AWSUtils = function(url_root, timestamp,
                        contest_start, contest_stop,
                        analysis_start, analysis_stop,
                        analysis_enabled, contest_id) {
    this.url = CMS.AWSUtils.create_url_builder(url_root);
    this.first_date = new Date();
    this.last_notification = timestamp;
    this.timestamp = timestamp;
    this.contest_start = contest_start;
    this.contest_stop = contest_stop;
    this.analysis_start = analysis_start;
    this.analysis_stop = analysis_stop;
    this.analysis_enabled = analysis_enabled;
    // Undefined on a page without contest: notifications are then global.
    this.contest_id = contest_id;
    this.file_asked_name = "";
    this.file_asked_url = "";
    this.notifications_pending = false;
    // Maps "service/shard/method" to whether a poll of that RPC is
    // still waiting for its reply (see poll_rpc_request).
    this.rpc_polls_pending = {};

    // Ask permission for desktop notifications
    if ("Notification" in window) {
        Notification.requestPermission();
    }
};


// The texts the page shows, by key, in the language of the page: base.html
// puts them in the data-messages attribute of <body>. This script loads in
// <head>, before the body exists, so they are read on the first use.
CMS.AWSUtils.messages = null;

/**
 * Return the message with the given key in the language of the page.
 *
 * key (string): the key of the message in base.html; if the page has no
 *     such message, the key itself is returned.
 * values (object): the values for the %(name)s placeholders, filled in one
 *     pass (a value that contains %(x)s is not filled again).
 * return (string): the text.
 */
CMS.AWSUtils.t = function(key, values) {
    if (CMS.AWSUtils.messages === null && document.body) {
        var raw = document.body.getAttribute("data-messages");
        CMS.AWSUtils.messages = raw === null ? {} : JSON.parse(raw);
    }
    var has = Object.prototype.hasOwnProperty;
    var messages = CMS.AWSUtils.messages || {};
    var text = has.call(messages, key) ? messages[key] : key;
    return text.replace(/%\(([^)]*)\)s/g, function(match, name) {
        return values && has.call(values, name) ? values[name] : match;
    });
};

/**
 * Return the text with &, < and > escaped, to put it in html.
 */
CMS.AWSUtils.escape_html = function(text) {
    return String(text).replace(/&/g, "&amp;").replace(/</g, "&lt;")
        .replace(/>/g, "&gt;");
};


CMS.AWSUtils.create_url_builder = function(url_root) {
    return function() {
        var url = url_root;
        for (var i = 0; i < arguments.length; ++i) {
            if (url.substr(-1) != "/") {
                url += "/";
            }
            url += encodeURIComponent(arguments[i]);
        }
        return url;
    };
};


/**
 * Displays a subpage over the current page with the specified
 * content.
 */
CMS.AWSUtils.prototype.display_subpage = function(elements) {
    var content = $("#subpage_content");
    content.empty();
    // TODO: update jQuery to allow appending of arrays of elements.
    for (var i = 0; i < elements.length; ++i) {
        elements[i].appendTo(content);
    }
    document.getElementById('subpage_popup').show();
};

// set up some event listeners for the subpage
window.addEventListener('DOMContentLoaded', () => {
    $('#subpage_close').on('click', () => {
        document.getElementById('subpage_popup').close();
    });
});

// The server rejects a bad save by redirecting back to the page, which shows
// the stored value again. Keep the text of the score parameters fields in
// sessionStorage across that round trip.
CMS.AWSUtils.SCORE_PARAMETERS_SELECTOR =
    "textarea[name^=score_type_parameters]";

// A rejected save redirects back at once, so an older draft is a leftover of
// a save that went through and must never be put back.
CMS.AWSUtils.DRAFT_MAX_AGE_MS = 30000;

CMS.AWSUtils.draft_key = function(field) {
    return "aws_draft:" + location.pathname + ":" + field.name;
};

// The server renders JSON compactly and with sorted keys, so formatting and
// key order alone are not a difference.
CMS.AWSUtils.normalize_json_text = function(text) {
    try {
        return JSON.stringify(JSON.parse(text), function(key, value) {
            if (value === null || typeof value !== "object" ||
                    Array.isArray(value)) {
                return value;
            }
            const sorted = {};
            for (const name of Object.keys(value).sort()) {
                sorted[name] = value[name];
            }
            return sorted;
        });
    } catch (error) {
        return text;
    }
};

CMS.AWSUtils.save_score_parameter_drafts = function(form) {
    const selector = CMS.AWSUtils.SCORE_PARAMETERS_SELECTOR;
    try {
        for (const field of form.querySelectorAll(selector)) {
            sessionStorage.setItem(
                CMS.AWSUtils.draft_key(field),
                JSON.stringify({text: field.value, time: Date.now()}));
        }
    } catch (error) {
        // No storage (e.g. a private window): the draft is just not kept.
    }
};

CMS.AWSUtils.restore_score_parameter_drafts = function(root) {
    const selector = CMS.AWSUtils.SCORE_PARAMETERS_SELECTOR;
    for (const field of (root || document).querySelectorAll(selector)) {
        try {
            const key = CMS.AWSUtils.draft_key(field);
            const raw = sessionStorage.getItem(key);
            if (raw === null) {
                continue;
            }
            // Each draft is used at most once, restored or not.
            sessionStorage.removeItem(key);
            const draft = JSON.parse(raw);
            const age = Date.now() - draft.time;
            if (typeof draft.text !== "string" ||
                    !(age <= CMS.AWSUtils.DRAFT_MAX_AGE_MS)) {
                continue;
            }
            const normalize = CMS.AWSUtils.normalize_json_text;
            if (normalize(draft.text) === normalize(field.value)) {
                // The save went through: the page shows what was typed.
                continue;
            }
            field.value = draft.text;
            const note = document.createElement("div");
            note.className = "hint";
            note.textContent = CMS.AWSUtils.t("restored_draft");
            field.after(note);
        } catch (error) {
            // No storage or an unreadable draft: keep the page's value.
        }
    }
};

window.addEventListener("DOMContentLoaded", function() {
    document.querySelectorAll("form").forEach(function(form) {
        if (form.querySelector(CMS.AWSUtils.SCORE_PARAMETERS_SELECTOR)) {
            form.addEventListener("submit", function() {
                CMS.AWSUtils.save_score_parameter_drafts(form);
            });
        }
    });
    CMS.AWSUtils.restore_score_parameter_drafts();
});

document.addEventListener('keydown', function(event) {
    if (event.key === "Escape") {
        document.getElementById('subpage_popup').close();
    }
});

/**
 * Return the highlight.js language of a file, by its extension. An unknown
 * one is plain text: the language is never guessed. A Karel .kcode file is in
 * one of two syntaxes, told apart by its text.
 */
CMS.AWSUtils.filename_to_lang = function(file_name, text) {
    // TODO: update if adding a new language to cms
    // (highlight.min.js needs its grammar too)
    const extension_to_lang = {
        "c": "c",
        "h": "c",
        "cpp": "cpp",
        "cc": "cpp",
        "cxx": "cpp",
        "c++": "cpp",
        "C": "cpp",
        "cs": "csharp",
        "go": "go",
        "hs": "haskell",
        "java": "java",
        "js": "javascript",
        "kj": "java",
        "kp": "delphi",
        "pas": "delphi",
        "php": "php",
        "py": "python",
        "rs": "rust",
    };
    const dot = file_name.lastIndexOf(".");
    const extension = file_name.slice(dot + 1);
    if (dot >= 0 && extension === "kcode") {
        // shortcut: a diff without the declaration is coloured as Pascal;
        // send the syntax from the server if that ever misleads.
        return /\bclass\s+program\b/.test(text) ? "java" : "delphi";
    }
    return dot >= 0 && Object.hasOwn(extension_to_lang, extension) ?
        extension_to_lang[extension] : "plaintext";
};

/**
 * Fill element (a jQuery object) with text highlighted as language, and
 * return it. File content only reaches the page escaped, as
 * hljs.highlight returns it.
 */
CMS.AWSUtils.fill_code = function(element, text, language) {
    // shortcut: highlight.js is quadratic on a long token, and its Haskell
    // grammar on a long run of blank space; such text is shown plain. Time
    // them again on an upgrade and lift the caps if it stops being so.
    if (/[^ \t\r\n]{100}|\s{1000}/.test(text)) {
        language = "plaintext";
    }
    // highlight.js ends a "//" comment at these two; C++ and Pascal do not.
    const shown = text.replace(/[\u2028\u2029]/g, "\ufffd");
    return element.html(hljs.highlight(shown, {language: language}).value);
};

/**
 * This is called when we receive file content, or an error message.
 *
 * file_name (string): the name of the requested file
 * url (string): the url of the file
 * response (string): the file content
 * error (string): The error message, or null if the request is
 *     successful.
 */
CMS.AWSUtils.prototype.file_received = function(response, error) {
    var file_name = this.file_asked_name;
    var url = this.file_asked_url;
    var elements = [];
    if (error != null) {
        alert(CMS.AWSUtils.t("file_request_failed"));
    } else {
        if (response.length > 100000) {
            elements.push($('<h1>').text(file_name));
            elements.push($('<a>').text(CMS.AWSUtils.t("download")).prop("href", url));
            this.display_subpage(elements);
            return;
        }
        var lang_name = CMS.AWSUtils.filename_to_lang(file_name, response);

        elements.push($('<h1>').text(file_name));
        elements.push($('<a>').text(CMS.AWSUtils.t("download")).prop("href", url));
        elements.push($('<span>').text(" - "))
        elements.push($('<a>').text(CMS.AWSUtils.t("copy")).prop('href', '#').on('click', (event) => {
            var range = document.createRange();
            var code_area = $('#subpage_content code')[0];
            range.setStartBefore(code_area);
            range.setEndAfter(code_area);
            window.getSelection().removeAllRanges();
            window.getSelection().addRange(range);
            // The selection loses the last line end: give the clipboard the
            // file itself.
            const put_file = (copy) => {
                copy.clipboardData.setData('text/plain', response);
                copy.preventDefault();
            };
            document.addEventListener('copy', put_file);
            // execCommand is deprecated, but this seems much less annoying than the new clipboard api
            document.execCommand('copy');
            document.removeEventListener('copy', put_file);
            event.preventDefault(); // prevent the <a> from navigating
        }));
        // The HTML parser turns CRLF and CR into LF. Do it first, so that
        // no highlight span ends between the two and doubles the line.
        const text = response.replace(/\r\n?/g, "\n");
        const lines = text.split("\n");
        // The end of the last line does not start another one.
        if (lines[lines.length - 1] === "") {
            lines.pop();
        }
        // Beside the code, not inside it, so that "Copy" takes only the code.
        const gutter = $('<span>').text(lines.map((_, i) => i + 1).join("\n"))
            .addClass('line-numbers').attr('aria-hidden', 'true');
        const codearea = CMS.AWSUtils.fill_code(
            $('<code>').addClass('language-' + lang_name), text, lang_name);
        elements.push($('<pre>').addClass('code-view').append(gutter).append(codearea));
        this.display_subpage(elements);
    }
};


/**
 * Displays a subpage with the content of the file at the specified
 * url.
 */
CMS.AWSUtils.prototype.show_file = function(file_name, url) {
    this.file_asked_name = file_name;
    this.file_asked_url = url;
    var file_received = this.bind_func(this, this.file_received);
    this.ajax_request(url, null, file_received);
};


/**
 * To be added to the onclick of an element named title_XXX. Hide/show
 * an element named XXX, and change the class of title_XXX between
 * toggling_on and toggling_off.
 */
CMS.AWSUtils.prototype.toggle_visibility = function() {
    var title = $(this);
    var item = $(this.id.replace("title_", "#").replace(".", "\\."));
    item.slideToggle("normal", function() {
        title.toggleClass("toggling_on toggling_off");
    });
};


/**
 * Display the notification to the user.
 *
 * type (string): can be "notification", "message", "question",
 *     "announcement".
 * timestamp (number): time of the notification.
 * subject (string): subject.
 * text (string): body of notification.
 */
CMS.AWSUtils.prototype.display_notification = function(type, timestamp,
                                                       subject, text,
                                                       contest_id) {
    if (this.last_notification < timestamp) {
        this.last_notification = timestamp;
    }
    var timestamp_int = parseInt(timestamp);
    var subject_string = $('<span>');
    if (type == "message") {
        subject_string = $("<span>").text(CMS.AWSUtils.t("private_message") + " ");
    } else if (type == "announcement") {
        subject_string = $("<span>").text(CMS.AWSUtils.t("announcement") + " ");
    } else if (type == "question") {
        subject_string = $("<span>").text(CMS.AWSUtils.t("question_reply") + " ");
    } else if (type == "new_question") {
        subject_string = $("<a>").text(CMS.AWSUtils.t("new_question") + " ")
            .prop("href", this.url("contest", contest_id, "questions"));
    }

    var self = this;
    var outer = $("#notifications");
    var timestamp_div = $("<div>")
        .addClass("notification_timestamp")
        .text(timestamp_int != 0 ? this.format_time_or_date(timestamp_int) : "");
    var subject_div = $("<div>")
        .addClass("notification_subject")
        .append(subject_string);
    var close_div = $('<div>').html("&times;").addClass("notification_close")
        .click(function() { self.close_notification(this); });
    var inner =
        $('<div>').addClass("notification").addClass("notification_type_" + type)
            .append(close_div)
            .append($('<div>').addClass("notification_msg")
                    .append(timestamp_div)
                    .append(subject_div.append($("<span>").text(subject)))
                    .append($("<div>").addClass("notification_text").text(text))
                   );
    outer.append(inner);

    // Trigger a desktop notification as well (but only if it's needed)
    if (type !== "notification") {
        this.desktop_notification(type, timestamp, subject, text);
    }
};


CMS.AWSUtils.prototype.desktop_notification = function(type, timestamp,
                                                       subject, text) {
    // Check desktop notifications support
    if (!("Notification" in window)) {
        return;
    }

    // Ask again, if it was not explicitly denied
    if (Notification.permission !== "granted" && Notification.permission !== "denied") {
        Notification.requestPermission();
    }

    // Create notification
    if (Notification.permission === "granted") {
        new Notification(subject, {
            "body": text,
            "icon": this.url("static", "favicon.ico")
        });
    }
};


/**
 * Update the number of unread private and public messages in the span
 * next to the title of the sections "overview" and "communication".
 *
 * delta_public (int): how many public unreads to add.
 * delta_private (int): how many public unreads to add.
 */
CMS.AWSUtils.prototype.update_unread_counts = function(delta_public, delta_private) {
    var unread_public = $("#unread_public");
    var unread_private = $("#unread_private");
    if (unread_public) {
        var msgs_public = parseInt(unread_public.text());
        msgs_public += delta_public;
        unread_public.text(msgs_public);
        if (msgs_public > 0) {
            unread_public.show();
        } else {
            unread_public.hide();
        }
    }
    if (unread_private) {
        var msgs_private = parseInt(unread_private.text());
        msgs_private += delta_private;
        unread_private.text(msgs_private);
        if (msgs_private > 0) {
            unread_private.show();
        } else {
            unread_private.hide();
        }
    }
};


/**
 * Ask CWS (via ajax, not rpc) to send to the user the new
 * notifications. Does nothing if the previous request is still pending,
 * so that a slow server is not piled up with requests.
 */
CMS.AWSUtils.prototype.update_notifications = function() {
    if (this.notifications_pending) {
        return;
    }
    this.notifications_pending = true;
    var self = this;
    var display_notification = this.bind_func(this, this.display_notification);
    var update_unread_counts = this.bind_func(this, this.update_unread_counts);
    this.ajax_request(
        this.url("notifications"),
        "last_notification=" + this.last_notification
            + (this.contest_id === undefined
               ? "" : "&contest_id=" + this.contest_id),
        function(response, error) {
            self.notifications_pending = false;
            if (error == null) {
                response = JSON.parse(response);
                var msgs_public = 0;
                var msgs_private = 0;
                for (var i = 0; i < response.length; i++) {
                    display_notification(
                        response[i].type,
                        response[i].timestamp,
                        response[i].subject,
                        response[i].text,
                        response[i].contest_id);
                    if (response[i].type == "announcement") {
                        msgs_public++;
                    } else if (response[i].type == "question"
                               || response[i].type == "message") {
                        msgs_private++;
                    }
                }
                update_unread_counts(msgs_public, msgs_private);
            }
        });
};


/**
 * For the close button of a notification.
 */
CMS.AWSUtils.prototype.close_notification = function(item) {
    var bubble = item.parentNode;
    if (bubble.className.indexOf("notification_type_announcement") != -1) {
        this.update_unread_counts(-1, 0);
    } else if (bubble.className.indexOf("notification_type_question") != -1
               || bubble.className.indexOf("notification_type_message") != -1) {
        this.update_unread_counts(0, -1);
    }
    bubble.parentNode.removeChild(item.parentNode);
};


/**
 * Provides table row comparator for specified column and order.
 */
function get_table_row_comparator(column_idx, numeric, ascending) {
    return function(a, b) {
        var valA = $(a).children("td").eq(column_idx).text();
        var valB = $(b).children("td").eq(column_idx).text();
        var result = numeric
            ? Number(valA) - Number(valB)
            : valA.localeCompare(valB);
        return ascending ? -result : result;
    }
}


/**
 * Sorts specified table by specified column in specified order.
 */
CMS.AWSUtils.sort_table = function(table, column_idx, ascending) {
    var initial_column_idx = table.data("initial_sort_column_idx");
    var ranks_column = table.data("ranks_column");
    column_idx += ranks_column ? 1 : 0;
    var table_rows = table
        .children("tbody")
        .children("tr");
    var column_header = table
        .children("thead")
        .children("tr")
        .children("th")
        .eq(column_idx);
    var settings = (column_header.attr("data-sort-settings") || "").split(" ");

    var numeric = settings.indexOf("numeric") >= 0;

    // If specified, flip column's natural order, e.g. due to meaning of values.
    if (settings.indexOf("reversed") >= 0) {
        ascending = !ascending;
    }

    // Normalize column index, converting negative to positive from the end.
    column_idx = column_header.index();

    // Reassign arrows to headers
    table.find(".column-sort").html("&varr;");
    column_header.find(".column-sort").html(ascending ? "&uarr;" : "&darr;");

    // Do the sorting, by initial column and then by selected column.
    table_rows = $(table_rows.toArray()
        .sort(get_table_row_comparator(initial_column_idx, numeric, ascending))
        .sort(get_table_row_comparator(column_idx, numeric, ascending)));
    table_rows.each(function(idx, row) {
        table.children("tbody").append(row)
    });

    if (ranks_column) {
        table_rows.each(function(idx, row) {
            $(row).children("td").first().text(idx + 1)
        });
    }
};


/**
 * Makes table sortable, adding ranks column and sorting buttons in header.
 */
CMS.AWSUtils.init_table_sort = function(table, ranks_column,
                                        initial_column_idx,
                                        initial_ascending) {
    table.addClass("sortable");
    var table_column_headers = table
        .children("thead")
        .children("tr");
    var table_rows = table
        .children("tbody")
        .children("tr");

    // Normalize column index, converting negative to positive from the end.
    initial_column_idx = table_column_headers
        .children("th")
        .eq(initial_column_idx)
        .index();

    table.data("ranks_column", ranks_column);
    table.data("initial_sort_column_idx", initial_column_idx);

    // Declaring sort settings.
    var previous_column_idx = initial_column_idx;
    var ascending = initial_ascending;

    // Add sorting indicators to column headers
    table_column_headers
        .children("th")
        .each(function(column_idx, header) {
            $("<a/>", {
                href: "#",
                class: "column-sort",
                click: function() {
                    ascending = !ascending && previous_column_idx == column_idx;
                    previous_column_idx = column_idx;
                    CMS.AWSUtils.sort_table(table, column_idx, ascending);
                }
            }).appendTo(header);
        });

    // Add ranks column
    if (ranks_column) {
        table_column_headers.prepend("<th>#</th>");
        table_rows.prepend("<td></td>");
    }

    // Do initial sorting
    CMS.AWSUtils.sort_table(table, initial_column_idx, initial_ascending);
};


/**
 * Return a string representation of the number with two digits.
 *
 * n (int): a number with one or two digits.
 * return (string): n as a string with two digits, maybe with a
 *     leading 0.
 */
CMS.AWSUtils.prototype.two_digits = function(n) {
    if (n < 10) {
        return "0" + n;
    } else {
        return "" + n;
    }
};


/**
 * Update the remaining time showed in the "remaining" div.
 */
CMS.AWSUtils.prototype.update_remaining_time = function() {
    var relevant_timestamp = null;
    var text = null;
    var now_timestamp = this.timestamp + (new Date() - this.first_date) / 1000;

    // based on the phase logic from cms/db/contest.py.
    if (now_timestamp < this.contest_start) {
        relevant_timestamp = this.contest_start;
        text = CMS.AWSUtils.t("to_start_of_contest") + " ";
    } else if (now_timestamp <= this.contest_stop) {
        relevant_timestamp = this.contest_stop;
        text = CMS.AWSUtils.t("to_end_of_contest") + " ";
    } else if (this.analysis_enabled && now_timestamp < this.analysis_start) {
        relevant_timestamp = this.analysis_start;
        text = CMS.AWSUtils.t("to_start_of_analysis") + " ";
    } else if (this.analysis_enabled && now_timestamp <= this.analysis_stop) {
        relevant_timestamp = this.analysis_stop;
        text = CMS.AWSUtils.t("to_end_of_analysis") + " ";
    }

    // We are in phase 3, nothing to show.
    if (relevant_timestamp === null) {
        $("#remaining_text").text("");
        $("#remaining_value").text("");
        return;
    }

    var countdown_sec = relevant_timestamp - now_timestamp;

    $("#remaining_text").text(text);
    $("#remaining_value").text(this.format_countdown(countdown_sec));
};


/**
 * Update the clock in the sidebar, one row per zone. The time is the
 * server time at page load plus the time elapsed since, so a wrong clock
 * of the browser does not matter. The offsets stay as they were at page
 * load, so a DST change while the page is open is ignored.
 *
 * zones (array): objects with the label of a zone and its offset_seconds
 *     from UTC.
 */
CMS.AWSUtils.prototype.update_clock = function(zones) {
    var now_timestamp = this.timestamp + (new Date() - this.first_date) / 1000;
    var clock = $("#clock").empty();
    zones.forEach(function(zone) {
        // The label is typed by an admin (contest timezone): use text().
        var time = new Date((now_timestamp + zone.offset_seconds) * 1000)
            .toISOString().slice(11, 19);
        clock.append($("<div>").text(zone.label + " " + time));
    });
};


/**
 * Convert a UTC date-time typed in a form to the server zone.
 *
 * text (string): what the field holds, in the format the server accepts
 *     (YYYY-MM-DD HH:MM:SS, with optional fractional seconds).
 * server (object): the clock row of the server zone: its offset_seconds
 *     and its timezone, the IANA name or null if the host has none.
 * return (string): "YYYY-MM-DD HH:MM:SS ZONE" for the typed instant (the
 *     zone, and its daylight saving, are those of that date, not of
 *     today), or "" if the text is empty or not a valid date-time.
 */
CMS.AWSUtils.prototype.utc_to_server_zone = function(text, server) {
    var match = /^(\d{4})-(\d{1,2})-(\d{1,2}) (\d{1,2}):(\d{1,2}):(\d{1,2})(?:\.\d{1,6})?$/
        .exec(text.trim());
    if (match === null) {
        return "";
    }
    var f = match.slice(1, 7).map(Number);
    var date = new Date(Date.UTC(f[0], f[1] - 1, f[2], f[3], f[4], f[5]));
    // Date.UTC rolls an impossible date (31 February) over: reject it.
    if (date.getUTCFullYear() != f[0] || date.getUTCMonth() != f[1] - 1
            || date.getUTCDate() != f[2] || date.getUTCHours() != f[3]
            || date.getUTCMinutes() != f[4] || date.getUTCSeconds() != f[5]) {
        return "";
    }
    if (server.timezone) {
        try {
            var parts = {};
            new Intl.DateTimeFormat("en-US", {
                timeZone: server.timezone, hourCycle: "h23",
                year: "numeric", month: "2-digit", day: "2-digit",
                hour: "2-digit", minute: "2-digit", second: "2-digit",
                timeZoneName: "short"
            }).formatToParts(date).forEach(function(part) {
                parts[part.type] = part.value;
            });
            // shortcut: en-US has no short name for some zones and
            // prints GMT+2 for them; upgrade if that confuses the operators.
            return parts.year + "-" + parts.month + "-" + parts.day + " "
                + parts.hour + ":" + parts.minute + ":" + parts.second
                + " " + parts.timeZoneName;
        } catch (e) {
            // An unknown name: use the fixed offset below.
        }
    }
    var seconds = server.offset_seconds;
    var minutes = Math.abs(seconds) / 60;
    return new Date(date.getTime() + seconds * 1000).toISOString()
        .slice(0, 19).replace("T", " ") + " UTC" + (seconds < 0 ? "-" : "+")
        + this.two_digits(Math.floor(minutes / 60)) + ":"
        + this.two_digits(minutes % 60);
};


/**
 * Show, to the right of every input marked data-utc-time, the time typed
 * in it (UTC) in the server zone, and keep it up to date while typing.
 * Does nothing on a page without such inputs.
 *
 * zones (array): the zones of the sidebar clock.
 */
CMS.AWSUtils.prototype.init_utc_hints = function(zones) {
    var utils = this;
    // shortcut: a server in UTC has no row, so it gets no hint (it would
    // repeat the typed time); add one if that is wanted.
    var server = zones.filter(function(zone) { return zone.server; })[0];
    if (server === undefined) {
        return;
    }
    $("[data-utc-time]").each(function() {
        var input = $(this);
        var hint = $('<span class="utc-local-hint">').insertAfter(input);
        var update = function() {
            var local = utils.utc_to_server_zone(input.val(), server);
            hint.text(local === "" ? "" : "= " + local);
        };
        input.on("input", update);
        update();
    });
};


/**
 * Check the status returned by an RPC call and display the error if
 * necessary, otherwise redirect to another page.
 *
 * url (string): the destination page if response is ok.
 * response (dict): the response returned by the RPC.
 */
CMS.AWSUtils.prototype.redirect_if_ok = function(url, response) {
    var msg = this.standard_response(response);
    if (msg != "") {
        alert(CMS.AWSUtils.t("unable_to_invalidate", {reason: msg}));
    } else {
        location.href = url;
    }
};


/**
 * Represent in a nice looking way a couple (job_type, submission_id)
 * coming from the backend.
 *
 * job (array): a tuple (job_type, submission_id, dataset_id)
 * returns (string): nice representation of job
 */
CMS.AWSUtils.prototype.repr_job = function(job) {
    var t = CMS.AWSUtils.t;
    var evaluating = false;
    var object_type = "???";
    if (job == null) {
        return t("not_available");
    } else if (job == "disabled") {
        return t("worker_disabled");
    } else if (job["type"] == 'compile') {
        object_type = 'submission';
    } else if (job["type"] == 'evaluate') {
        evaluating = true;
        object_type = 'submission';
    } else if (job["type"] == 'compile_test') {
        object_type = 'user_test';
    } else if (job["type"] == 'evaluate_test') {
        evaluating = true;
        object_type = 'user_test';
    }

    // The links are built here and passed as values, so that each
    // sentence is one message.
    var values = {
        object_id: job["object_id"],
        dataset_id: job["dataset_id"],
        result_url: this.url("submission", job["object_id"], job["dataset_id"]),
        submission_url: this.url("submission", job["object_id"]),
        dataset_url: this.url("dataset", job["dataset_id"])
    };
    if (object_type == 'submission') {
        return (evaluating ? t("evaluating_submission", values)
                           : t("compiling_submission", values))
            + (evaluating && job["multiplicity"]
               ? " " + t("in_queue", {count: job["multiplicity"]})
               : "")
            + (job["testcase_codename"]
               ? " " + t("testcase", {
                   codename: CMS.AWSUtils.escape_html(job["testcase_codename"])
               })
               : "");
    } else {
        return evaluating ? t("evaluating_user_test", values)
                          : t("compiling_user_test", values);
    }
};


/**
 * Format time as hours, minutes and seconds ago.
 *
 * time (int): a unix time.
 * returns (string): representation of time as "[[H hour(s), ]M
 *     minute(s), ]S second(s)".
 */
CMS.AWSUtils.prototype.repr_time_ago = function(time) {
    if (time == null) {
        return CMS.AWSUtils.t("not_available");
    }
    var diff = parseInt((new Date()).getTime() / 1000 - time);
    var res = "";

    var s = diff % 60;
    diff = diff - s;
    // shortcut: no plural forms, every text is count-free ("(s)").
    res = s + " " + CMS.AWSUtils.t("second(s)");
    if (diff == 0) {
        return res;
    }
    diff /= 60;

    var m = diff % 60;
    diff -= m;
    res = m + " " + CMS.AWSUtils.t("minute(s)") + ", " + res;
    if (diff == 0) {
        return res;
    }
    diff /= 60;

    var h = diff;
    res = h + " " + CMS.AWSUtils.t("hour(s)") + ", " + res;
    return res;
};


/**
 * Format time as hours, minutes and seconds ago.
 *
 * time (int): a unix time.
 * returns (string): representation of time as "[[HH:]MM:]SS]".
 */
CMS.AWSUtils.prototype.repr_time_ago_short = function(time) {
    if (time == null) {
        return CMS.AWSUtils.t("not_available");
    }
    var diff = parseInt((new Date()).getTime() / 1000 - time);
    var res = "";

    var s = diff % 60;
    diff = diff - s;
    if (diff > 0) {
        res = this.two_digits(s);
    } else {
        return "" + s;
    }
    diff /= 60;

    var m = diff % 60;
    diff -= m;
    if (diff > 0) {
        res = this.two_digits(m) + ":" + res;
    } else {
        return m + ":" + res;
    }
    diff /= 60;

    var h = diff;
    res = h + ":" + res;
    return res;
};


/**
 * Return timestamp formatted as HH:MM:SS UTC.
 *
 * timestamp (int): unix time.
 * return (string): timestamp formatted as above.
 */
CMS.AWSUtils.prototype.format_time = function(timestamp) {
    var date = new Date(timestamp * 1000);
    var hours = this.two_digits(date.getUTCHours());
    var minutes = this.two_digits(date.getUTCMinutes());
    var seconds = this.two_digits(date.getUTCSeconds());
    return hours + ":" + minutes + ":" + seconds + " UTC";
};


/**
 * Return the time difference formatted as HHHH:MM:SS.
 *
 * timestamp (int): a time delta in s.
 * return (string): timestamp formatted as above.
 */
CMS.AWSUtils.prototype.format_countdown = function(countdown) {
    var hours = countdown / 60 / 60;
    var hours_rounded = Math.floor(hours);
    var minutes = countdown / 60 - (60 * hours_rounded);
    var minutes_rounded = Math.floor(minutes);
    var seconds = countdown - (60 * 60 * hours_rounded)
        - (60 * minutes_rounded);
    var seconds_rounded = Math.floor(seconds);
    return hours_rounded + ":" + this.two_digits(minutes_rounded) + ":"
        + this.two_digits(seconds_rounded);
};


/**
 * Return timestamp formatted as HH:MM:SS UTC, dd/mm/yyyy.
 *
 * timestamp (int): unix time.
 * return (string): timestamp formatted as above.
 */
CMS.AWSUtils.prototype.format_datetime = function(timestamp) {
    var time = this.format_time(timestamp);
    var date = new Date(timestamp * 1000);
    var days = this.two_digits(date.getUTCDate());
    var months = this.two_digits(date.getUTCMonth() + 1); // months are 0-11
    var years = date.getUTCFullYear();
    return time + ", " + days + "/" + months + "/" + years;
};


/**
 * Return timestamp formatted as HH:MM:SS UTC if the date is the same
 * date as today (in UTC), as a complete date + time if the date is
 * different.
 *
 * timestamp (int): unix time.
 * return (string): timestamp formatted as above.
 */
CMS.AWSUtils.prototype.format_time_or_date = function(timestamp) {
    var today = (new Date()).toISOString().slice(0, 10);
    var date = new Date(timestamp * 1000);
    if (today == date.toISOString().slice(0, 10)) {
        return this.format_time(timestamp);
    } else {
        return this.format_datetime(timestamp);
    }
};


/**
 * If the response is for a standard error (unconnected, ...)  then
 * return an appropriate message, otherwise return "".
 *
 * response (object): an rpc response.
 * return (string): appropriate message or "".
 */
CMS.AWSUtils.prototype.standard_response = function(response) {
    if (response['status'] != 'ok') {
        var msg = CMS.AWSUtils.t("unexpected_reply", {
            status: CMS.AWSUtils.escape_html(response['status'])
        });
        if (response['status'] == 'unconnected') {
            msg = CMS.AWSUtils.t("service_not_connected");
        } else if (response['status'] == 'not authorized') {
            msg = CMS.AWSUtils.t("not_authorized");
        } else if (response['status'] == 'fail') {
            msg = CMS.AWSUtils.t("service_call_failed");
        }
        return msg;
    }
    return "";
};


CMS.AWSUtils.prototype.show_page = function(item, page, elements_per_page) {
    elements_per_page = elements_per_page || 5;

    var children = $("#paged_content_" + item).children();
    var npages = Math.ceil(children.length / elements_per_page);
    var final_page = Math.min(page, npages) - 1;
    children.each(function(i, child) {
        if (i >= elements_per_page * final_page
            && i < elements_per_page * (final_page + 1)) {
            $(child).show();
        } else {
            $(child).hide();
        }
    });

    var self = this;
    var selector = $("#page_selector_" + item);
    selector.empty();
    selector.append(CMS.AWSUtils.t("pages") + " ");
    for (var i = 1; i <= npages; i++) {
        if (i != page) {
            selector.append($("<a>").text(i + " ")
                            .click(function(j) {
                                return function() {
                                    self.show_page(item, j, elements_per_page);
                                    return false;
                                };
                            }(i)));
        } else {
            selector.append(i + " ");
        }
    }
};


/**
 * Returns a function binded to an object - useful in case we need to
 * send callback that needs to access to the "this" object.
 *
 * Example:
 * var f = this.utils.bind_func(this, this.cb);
 * function_that_needs_a_cb(function(data) { f(data); });
 *
 * object (object): the object to bind to
 * method (function): the function to bind
 * returns (function): the binded function
 */
CMS.AWSUtils.prototype.bind_func = function(object, method) {
    return function() {
        return method.apply(object, arguments);
    };
};


/**
 * Perform an AJAX GET request.
 *
 * url (string): the url of the resource.
 * args (string|null): the arguments already encoded.
 * callback (function): the function to call with the response.
 */
CMS.AWSUtils.prototype.ajax_request = function(url, args, callback) {
    if (args != null) {
        url = url + "?" + args;
    }
    var jqxhr = $.get(url);
    jqxhr.done(function(data) {
        callback(data, null);
    });
    jqxhr.fail(function() {
        callback(null, jqxhr.status);
    });
};


/**
 * How long (in milliseconds) a polling RPC request is waited for
 * before being abandoned.
 */
CMS.AWSUtils.RPC_POLL_TIMEOUT = 20000;


/**
 * Call a RPC method (see cmsrpc_request) on behalf of a periodic poll.
 *
 * Differently from cmsrpc_request, it does nothing if the previous
 * poll of the same RPC (same service, shard and method) is still
 * pending, so that a slow service is not piled up with requests. A
 * request that gets no reply within RPC_POLL_TIMEOUT is abandoned and
 * callback is called with a "fail" status, as for any other failure.
 * If the server rejects the request as not authorized (HTTP 403, for
 * example because the admin session expired), on_unauthorized is
 * called first, so that the page can stop polling, and then callback
 * is called as usual, with a "not authorized" status.
 *
 * service, shard, method, args: as in cmsrpc_request.
 * callback (function): called with the response, as in cmsrpc_request.
 * on_unauthorized (function): called, without arguments, on HTTP 403.
 * return (object|null): the XHR object, or null if no request was sent.
 */
CMS.AWSUtils.prototype.poll_rpc_request = function(
    service, shard, method, args, callback, on_unauthorized) {
    var key = service + "/" + shard + "/" + method;
    if (this.rpc_polls_pending[key]) {
        return null;
    }
    this.rpc_polls_pending[key] = true;
    var self = this;
    var timer = null;
    var jqxhr = cmsrpc_request(
        service, shard, method, args,
        function(response) {
            clearTimeout(timer);
            self.rpc_polls_pending[key] = false;
            if (response["status"] === "not authorized") {
                // Stop first, so that a failing callback cannot prevent it.
                on_unauthorized();
            }
            callback(response);
        });
    // Aborting makes the request fail, which runs the function above.
    timer = setTimeout(function() {
        jqxhr.abort();
    }, CMS.AWSUtils.RPC_POLL_TIMEOUT);
    return jqxhr;
};


/**
 * Sends a request and on success redirect to the page
 * specified in the response, if present.
 */
CMS.AWSUtils.ajax_edit_request = function(type, url) {
    var settings = {
        "type": type,
        headers: {"X-XSRFToken": get_cookie("_xsrf")}
    };
    settings["success"] = function(data_redirect_url) {
        if (data_redirect_url) {
            window.location.replace(data_redirect_url);
        }
    };
    $.ajax(url, settings);
};


/**
 * Sends a delete request and on success redirect to the page
 * specified in the response, if present.
 */
CMS.AWSUtils.ajax_delete = function(url) {
    CMS.AWSUtils.ajax_edit_request("DELETE", url);
};


/**
 * Sends a post request and on success. See AWSUtils.ajax_request
 * for more details.
 */
CMS.AWSUtils.ajax_post = function(url) {
    CMS.AWSUtils.ajax_edit_request("POST", url);
};


/**
 * Used by templates/macro/question.html.
 * Toggles visibility of the question reply box.
 */
CMS.AWSUtils.prototype.question_reply_toggle = function(event, invoker) {
    var obj = invoker.parentElement.parentElement.querySelector(".reply_question");
    if (obj.style.display != "block") {
        obj.style.display = "block";
        invoker.innerHTML = CMS.AWSUtils.t("hide_reply");
    } else {
        obj.style.display = "none";
        invoker.innerHTML = CMS.AWSUtils.t("reply");
    }
    event.preventDefault();
}

/**
 * Used by templates/macro/question.html.
 * Updates visibility of answer box when choosing quick answers.
 */
CMS.AWSUtils.prototype.update_additional_answer = function(event, invoker) {
    var obj = $(invoker).parent().find(".alternative_answer");
    if (invoker.value == "other") {
        obj.css("display", "");
    } else {
        obj.css("display", "none");
    }
}

/**
 * Used by templates/macro/markdown_input.html.
 * Asks the server to render the markdown input and displays it.
 */
CMS.AWSUtils.prototype.render_markdown_preview = function(target) {
    var form_element = $(target).closest("form");
    var md_text = form_element.find(".markdown_input").val();
    $.ajax({
        type: "POST",
        url: this.url("render_markdown"),
        data: {input: md_text},
        dataType: "text",
        headers: {"X-XSRFToken": get_cookie("_xsrf")},
        success: function(response) {
            form_element.find(".markdown_preview").html(response);
        },
    });
}

/**
 * Handlers for diffing submissions.
 */

/**
 * Shows/hides the diff radio buttons when opening/closing the diff section.
 */
CMS.AWSUtils.prototype.update_diffchooser = function() {
    var el = document.getElementById("diffchooser");
    if(el.open) {
        $("#submissions_table").addClass("diff-open");
    } else {
        $("#submissions_table").removeClass("diff-open");
    }
}

/**
 * Updates the submission ID inputs when clicking diff radio buttons.
 */
CMS.AWSUtils.prototype.update_diff_ids = function(ev) {
    var name = ev.target.name;
    var sub_id = ev.target.dataset.submission;
    if(name == "diff-radio-old") {
        $("#diff-old-input").val(sub_id);
    } else {
        $("#diff-new-input").val(sub_id);
    }
}

/**
 * Return a <code> element with the lines of a unified diff: the added and
 * removed ones marked, each highlighted as language without its first
 * character, the "+", "-" or space.
 */
CMS.AWSUtils.diff_code = function(diff, language) {
    const kinds = {"+": "diff-added", "-": "diff-removed", " ": "diff-context"};
    const codearea = $('<code>').addClass('language-' + language);
    // shortcut: each line is highlighted alone, so the next lines of a block
    // comment or string are coloured as code. Highlight both versions whole
    // if that ever misleads.
    for (const line of diff.split("\n")) {
        const element = $('<span>');
        // The server sends no "---" or "+++" header: a line that starts
        // like one is a removed or added line.
        if (Object.hasOwn(kinds, line[0])) {
            CMS.AWSUtils.fill_code(element, line.slice(1), language)
                .addClass(kinds[line[0]])
                .prepend(document.createTextNode(line[0]));
        } else {
            element.text(line).addClass('diff-hunk');
        }
        codearea.append(element.append(document.createTextNode("\n")));
    }
    return codearea;
};

/**
 * Renders a diff that was received from the server.
 */
CMS.AWSUtils.prototype.show_diff = function(response, error) {
    if(error !== null) {
        this.display_subpage([$('<p>').text(CMS.AWSUtils.t("error", {error: error}))]);
        return;
    }
    var elements = [];
    if(response.message !== null) {
        elements.push($('<p>').text(response.message));
    }
    for(let x of response.files) {
        elements.push($('<h2>').text(x.fname));
        if('status' in x) {
            elements.push($('<p>').text(x.status));
            continue;
        }
        var lang_name = CMS.AWSUtils.filename_to_lang(x.fname, x.diff);
        const codearea = CMS.AWSUtils.diff_code(x.diff, lang_name);
        elements.push($('<pre>').addClass('code-view').append(codearea));
    }
    this.display_subpage(elements);
}

/**
 * Called when "Diff" button is clicked, requests the diff from the server.
 */
CMS.AWSUtils.prototype.do_diff = function() {
    var old_id = $("#diff-old-input").val();
    var new_id = $("#diff-new-input").val();
    var show_diff = this.bind_func(this, this.show_diff);
    this.ajax_request(this.url("submission_diff", old_id, new_id), null, show_diff);
}
