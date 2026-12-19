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

import js from "@eslint/js";
import { defineConfig, globalIgnores } from "eslint/config";
import globals from "globals";

// Names that one script or template of a page defines and another one uses.
// Read-only, so that assigning one from a script that does not define it
// still fails.
function sharedNames(directory, names) {
    return {
        files: [`${directory}/**/*.js`],
        languageOptions: {
            globals: Object.fromEntries(names.map((n) => [n, "readonly"])),
        },
    };
}

export default defineConfig([
    // Vendored files.
    globalIgnores([
        "**/*.min.js",
        "cms/server/static/jq/**",
        "cmsranking/static/lib/**",
        "cms/server/admin/static/prism.js",
    ]),
    js.configs.recommended,
    {
        files: ["**/*.js"],
        languageOptions: {
            sourceType: "script",
            globals: { ...globals.browser, ...globals.jquery },
        },
        rules: {
            // A script may declare the name it shares with the others.
            "no-redeclare": ["error", { builtinGlobals: false }],
            // Top-level names are used by other scripts and templates.
            "no-unused-vars": ["error", { vars: "local" }],

            "eqeqeq": ["error", "smart"],
            "no-eval": "error",
            "no-extend-native": "error",
            "no-new-func": "error",
            "no-new": "error",
            "no-self-compare": "error",
            "no-useless-escape": "error",
            "no-label-var": "error",
            "no-shadow-restricted-names": "error",
        },
    },
    sharedNames("cms/server/admin/static", [
        "get_cookie",  // web_rpc.js
        "hljs",        // highlight.min.js
        "Prism",       // prism.js
        "utils",       // templates/base.html
    ]),
    sharedNames("cms/server/contest/static", [
        "LANGUAGES",   // templates/contest.html
    ]),
    sharedNames("cmsranking/static", [
        "Chart",                      // Chart.js
        "Config", "PublicConfig",     // Config.js
        "DataStore", "round_to_str",  // DataStore.js
        "HistoryStore",               // HistoryStore.js
        "I18n",                       // i18n.js
        "Overview",                   // Overview.js
        "Raphael",                    // lib/raphael.js
        "Scoreboard",                 // Scoreboard.js
        "TeamSearch",                 // TeamSearch.js
        "TimeView", "format_time",    // TimeView.js
        "UserDetail",                 // UserDetail.js
    ]),
    {
        // Config.js replaces its own default with the server's answer.
        files: ["cmsranking/static/Config.js"],
        languageOptions: { globals: { PublicConfig: "writable" } },
    },
]);
