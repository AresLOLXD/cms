/* Contest Management System
 * Copyright © 2026 Ares Ulises Juárez Martínez <aresulises8@hotmail.com>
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

/* Light/dark theme: the choice (light, dark or system) is kept in
 * localStorage under "cms.theme" and shown as data-theme on <html>;
 * with "system" the attribute is absent and the CSS media query decides.
 * Bootstrap 5.3 reads data-bs-theme instead, which is always "light" or
 * "dark": with "system" it holds the system preference and follows it.
 *
 * Load it synchronously in <head>, so the attributes are set before the body
 * is painted. The page may have a <select id="theme"> with the options
 * system, light and dark, which this script wires.
 *
 * cmsranking/static/theme.js MUST be an identical copy of this file
 * (a unit test checks it).
 */

(function () {
    "use strict";

    var KEY = "cms.theme";
    var root = document.documentElement;
    var systemDark = window.matchMedia
        ? window.matchMedia("(prefers-color-scheme: dark)") : null;
    // The choice applied to this page; storage may not hold it.
    var current;

    // Every storage access may throw (blocked storage, private mode).
    function readChoice() {
        try {
            var value = window.localStorage.getItem(KEY);
            return value === "light" || value === "dark" ? value : "system";
        } catch (e) {
            return "system";
        }
    }

    function writeChoice(choice) {
        try {
            if (choice === "system") {
                window.localStorage.removeItem(KEY);
            } else {
                window.localStorage.setItem(KEY, choice);
            }
        } catch (e) {
            // The choice still applies to this page, just not to the next.
        }
    }

    function apply(choice) {
        var shown = choice;
        current = choice;
        if (choice === "system") {
            root.removeAttribute("data-theme");
            shown = systemDark && systemDark.matches ? "dark" : "light";
        } else {
            root.setAttribute("data-theme", choice);
        }
        root.setAttribute("data-bs-theme", shown);
    }

    apply(readChoice());

    // shortcut: Safari < 14 has no addEventListener here and sees a system
    // change only on reload; add addListener if it must follow it live.
    if (systemDark && systemDark.addEventListener) {
        systemDark.addEventListener("change", function () {
            if (current === "system") {
                apply(current);
            }
        });
    }

    document.addEventListener("DOMContentLoaded", function () {
        var select = document.getElementById("theme");
        if (!select) {
            return;
        }
        select.value = readChoice();
        select.addEventListener("change", function () {
            writeChoice(select.value);
            apply(select.value);
        });
    });
})();
