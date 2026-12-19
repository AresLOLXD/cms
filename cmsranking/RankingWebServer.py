#!/usr/bin/env python3

# Contest Management System - http://cms-dev.github.io/
# Copyright © 2011-2017 Luca Wehrstedt <luca.wehrstedt@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

import argparse
import atexit
import functools
import importlib.resources
import json
import logging
import os
import pprint
import re
import shutil
import signal
import time
from collections.abc import Callable
from datetime import datetime, timezone

import gevent
from gevent.pywsgi import WSGIServer
from werkzeug.datastructures import WWWAuthenticate
from werkzeug.exceptions import HTTPException, BadRequest, Unauthorized, \
    Forbidden, NotFound, NotAcceptable, UnsupportedMediaType
from werkzeug.routing import Map, Rule
from werkzeug.utils import redirect
from werkzeug.wrappers import Request, Response
from werkzeug.wsgi import responder, wrap_file
from werkzeug.middleware.shared_data import SharedDataMiddleware
from werkzeug.middleware.dispatcher import DispatcherMiddleware

# Needed for initialization. Do not remove.
import cmsranking.Logger  # noqa
from cmscommon.eventsource import EventSource
from cmscommon.ranking_groups import is_valid_group_name
from cmsranking.Config import Config, PublicConfig, load_config
from cmsranking.Contest import Contest
from cmsranking.Entity import InvalidData
from cmsranking.Scoring import ScoringStore
from cmsranking.seed import seed_faces, seed_flags_and_teams, seed_logo
from cmsranking.Store import Store
from cmsranking.Subchange import Subchange
from cmsranking.Submission import Submission
from cmsranking.Task import Task
from cmsranking.Team import Team
from cmsranking.User import User
from cmsranking.visibility import FREEZE_AT_ENVIRON, VisibilityGuard


logger = logging.getLogger(__name__)


class CustomUnauthorized(Unauthorized):

    def __init__(self, realm_name: str):
        super().__init__()
        self.realm_name = realm_name

    def get_response(self, environ=None):
        response = super().get_response(environ)
        response.www_authenticate = WWWAuthenticate('basic', {'realm': self.realm_name})
        return response


class StoreHandler:

    def __init__(self, store: Store, username: str, password: str, realm_name: str):
        self.store = store
        self.username = username
        self.password = password
        self.realm_name = realm_name

        self.router = Map([
            Rule("/<key>", methods=["GET"], endpoint="get"),
            Rule("/", methods=["GET"], endpoint="get_list"),
            Rule("/<key>", methods=["PUT"], endpoint="put"),
            Rule("/", methods=["PUT"], endpoint="put_list"),
            Rule("/<key>", methods=["DELETE"], endpoint="delete"),
            Rule("/", methods=["DELETE"], endpoint="delete_list"),
        ])

    def __call__(self, environ, start_response):
        return self.wsgi_app(environ, start_response)

    @responder
    def wsgi_app(self, environ, start_response):
        route = self.router.bind_to_environ(environ)
        try:
            endpoint, args = route.match()
        except HTTPException as exc:
            return exc

        request = Request(environ)

        response = Response()

        try:
            if endpoint == "get":
                self.get(request, response, args["key"])
            elif endpoint == "get_list":
                self.get_list(request, response)
            elif endpoint == "put":
                self.put(request, response, args["key"])
            elif endpoint == "put_list":
                self.put_list(request, response)
            elif endpoint == "delete":
                self.delete(request, response, args["key"])
            elif endpoint == "delete_list":
                self.delete_list(request, response)
            else:
                raise RuntimeError()
        except HTTPException as exc:
            return exc

        return response

    def authorized(self, request: Request):
        return request.authorization is not None and \
            request.authorization.type == "basic" and \
            request.authorization.username == self.username and \
            request.authorization.password == self.password

    def get(self, request: Request, response: Response, key: str):
        # Limit charset of keys.
        if re.fullmatch("[A-Za-z0-9_]+", key) is None:
            return NotFound()
        if key not in self.store:
            raise NotFound()

        response.status_code = 200
        response.headers['Timestamp'] = "%0.6f" % time.time()
        response.mimetype = "application/json"
        response.data = json.dumps(self.store.retrieve(key))

    def get_list(self, request: Request, response: Response):
        response.status_code = 200
        response.headers['Timestamp'] = "%0.6f" % time.time()
        response.mimetype = "application/json"
        response.data = json.dumps(self.store.retrieve_list())

    def put(self, request: Request, response: Response, key: str):
        # Limit charset of keys.
        if re.fullmatch("[A-Za-z0-9_]+", key) is None:
            return Forbidden()
        if not self.authorized(request):
            logger.warning("Unauthorized request.",
                           extra={'location': request.url,
                                  'details': repr(request.authorization)})
            raise CustomUnauthorized(self.realm_name)
        if request.mimetype != "application/json":
            logger.warning("Unsupported MIME type.",
                           extra={'location': request.url,
                                  'details': request.mimetype})
            raise UnsupportedMediaType()

        try:
            data = json.load(request.stream)
        except (TypeError, ValueError):
            logger.warning("Wrong JSON.",
                           extra={'location': request.url})
            raise BadRequest()

        try:
            if key not in self.store:
                self.store.create(key, data)
            else:
                self.store.update(key, data)
        except InvalidData as err:
            logger.warning("Invalid data: %s" % str(err), exc_info=False,
                           extra={'location': request.url,
                                  'details': pprint.pformat(data)})
            raise BadRequest()

        response.status_code = 204

    def put_list(self, request: Request, response: Response):
        if not self.authorized(request):
            logger.info("Unauthorized request.",
                        extra={'location': request.url,
                               'details': repr(request.authorization)})
            raise CustomUnauthorized(self.realm_name)
        if request.mimetype != "application/json":
            logger.warning("Unsupported MIME type.",
                           extra={'location': request.url,
                                  'details': request.mimetype})
            raise UnsupportedMediaType()

        try:
            data = json.load(request.stream)
        except (TypeError, ValueError):
            logger.warning("Wrong JSON.",
                           extra={'location': request.url})
            raise BadRequest()

        try:
            self.store.merge_list(data)
        except InvalidData as err:
            logger.warning("Invalid data: %s" % str(err), exc_info=False,
                           extra={'location': request.url,
                                  'details': pprint.pformat(data)})
            raise BadRequest()

        response.status_code = 204

    def delete(self, request: Request, response: Response, key: str):
        # Limit charset of keys.
        if re.fullmatch("[A-Za-z0-9_]+", key) is None:
            return NotFound()
        if key not in self.store:
            raise NotFound()
        if not self.authorized(request):
            logger.info("Unauthorized request.",
                        extra={'location': request.url,
                               'details': repr(request.authorization)})
            raise CustomUnauthorized(self.realm_name)

        self.store.delete(key)

        response.status_code = 204

    def delete_list(self, request: Request, response: Response):
        if not self.authorized(request):
            logger.info("Unauthorized request.",
                        extra={'location': request.url,
                               'details': repr(request.authorization)})
            raise CustomUnauthorized(self.realm_name)

        self.store.delete_list()

        response.status_code = 204


class DataWatcher(EventSource):
    """Receive the messages from the entities store and redirect them."""

    def __init__(self, stores: dict[str, Store], buffer_size: int):
        self._CACHE_SIZE = buffer_size
        EventSource.__init__(self)

        stores["contest"].add_create_callback(
            functools.partial(self.callback, "contest", "create"))
        stores["contest"].add_update_callback(
            functools.partial(self.callback, "contest", "update"))
        stores["contest"].add_delete_callback(
            functools.partial(self.callback, "contest", "delete"))

        stores["task"].add_create_callback(
            functools.partial(self.callback, "task", "create"))
        stores["task"].add_update_callback(
            functools.partial(self.callback, "task", "update"))
        stores["task"].add_delete_callback(
            functools.partial(self.callback, "task", "delete"))

        stores["team"].add_create_callback(
            functools.partial(self.callback, "team", "create"))
        stores["team"].add_update_callback(
            functools.partial(self.callback, "team", "update"))
        stores["team"].add_delete_callback(
            functools.partial(self.callback, "team", "delete"))

        stores["user"].add_create_callback(
            functools.partial(self.callback, "user", "create"))
        stores["user"].add_update_callback(
            functools.partial(self.callback, "user", "update"))
        stores["user"].add_delete_callback(
            functools.partial(self.callback, "user", "delete"))

        stores["scoring"].add_score_callback(self.score_callback)

    def callback(self, entity: str, event: str, key: str, *args):
        self.send(entity, "%s %s" % (event, key))

    def score_callback(self, user: str, task: str, score: float):
        self.send("score", "%s %s %s" % (user, task, str(score)))

    def dropped_events(self, environ) -> frozenset[str]:
        """Keep the score events off a stream served as of a freeze.

        environ: the WSGI environ of the request.

        return: the score events if the visibility guard serves the
            request as of a freeze time, else nothing.

        """
        if environ.get(FREEZE_AT_ENVIRON) is not None:
            return frozenset({"score"})
        return frozenset()


class SubListHandler:

    def __init__(self, stores: dict[str, Store]):
        self.task_store: Store[Task] = stores["task"]
        self.scoring_store: ScoringStore = stores["scoring"]

        self.router = Map([
            Rule("/<user_id>", methods=["GET"], endpoint="sublist"),
        ])

    def __call__(self, environ, start_response):
        return self.wsgi_app(environ, start_response)

    def wsgi_app(self, environ, start_response):
        route = self.router.bind_to_environ(environ)
        try:
            endpoint, args = route.match()
        except HTTPException as exc:
            return exc(environ, start_response)

        assert endpoint == "sublist"

        request = Request(environ)

        if request.accept_mimetypes.quality("application/json") <= 0:
            raise NotAcceptable()

        result: list[Submission] = list()
        freeze_at = environ.get(FREEZE_AT_ENVIRON)
        for task_id in self.task_store._store.keys():
            if freeze_at is None:
                subs = self.scoring_store.get_submissions(
                    args["user_id"], task_id)
            else:
                subs = self.scoring_store.get_submissions_at(
                    args["user_id"], task_id, freeze_at)
            result.extend(subs.values())
        result.sort(key=lambda x: (x.task, x.time))
        result = list(a.__dict__ for a in result)

        response = Response()
        response.status_code = 200
        response.mimetype = "application/json"
        response.data = json.dumps(result)

        return response(environ, start_response)


class HistoryHandler:

    def __init__(self, stores: dict[str, Store]):
        self.scoring_store: ScoringStore = stores["scoring"]

    def __call__(self, environ, start_response):
        return self.wsgi_app(environ, start_response)

    def wsgi_app(self, environ, start_response):
        request = Request(environ)

        if request.accept_mimetypes.quality("application/json") <= 0:
            raise NotAcceptable()

        result = list(self.scoring_store.get_global_history(
            until=environ.get(FREEZE_AT_ENVIRON)))

        response = Response()
        response.status_code = 200
        response.mimetype = "application/json"
        response.data = json.dumps(result)

        return response(environ, start_response)


class ScoreHandler:

    def __init__(self, stores: dict[str, Store]):
        self.scoring_store: ScoringStore = stores["scoring"]

    def __call__(self, environ, start_response):
        return self.wsgi_app(environ, start_response)

    def wsgi_app(self, environ, start_response):
        request = Request(environ)

        if request.accept_mimetypes.quality("application/json") <= 0:
            raise NotAcceptable()

        result: dict[str, dict[str, float]]
        freeze_at = environ.get(FREEZE_AT_ENVIRON)
        if freeze_at is not None:
            result = self.scoring_store.get_scores_at(freeze_at)
        else:
            result = dict()
            for u_id, tasks in self.scoring_store._scores.items():
                for t_id, score in tasks.items():
                    if score.get_score() > 0.0:
                        result.setdefault(u_id, dict())[t_id] = \
                            score.get_score()

        response = Response()
        response.status_code = 200
        response.headers['Timestamp'] = "%0.6f" % time.time()
        response.mimetype = "application/json"
        response.data = json.dumps(result)

        return response(environ, start_response)


class ImageHandler:
    EXT_TO_MIME = {
        'png': 'image/png',
        'jpg': 'image/jpeg',
        'gif': 'image/gif',
        'bmp': 'image/bmp'
    }

    MIME_TO_EXT = dict((v, k) for k, v in EXT_TO_MIME.items())

    def __init__(self, location: str, fallback: str):
        self.location = location
        self.fallback = fallback

        self.router = Map([
            Rule("/<name>", methods=["GET"], endpoint="get"),
        ])

    def __call__(self, environ, start_response):
        return self.wsgi_app(environ, start_response)

    @responder
    def wsgi_app(self, environ, start_response):
        route = self.router.bind_to_environ(environ)
        try:
            endpoint, args = route.match()
        except HTTPException as exc:
            return exc

        location = self.location % args

        request = Request(environ)

        response = Response()

        available: list[str] = list()
        for extension, mimetype in self.EXT_TO_MIME.items():
            if os.path.isfile(location + '.' + extension):
                available.append(mimetype)
        mimetype = request.accept_mimetypes.best_match(available)
        if mimetype is not None:
            path = "%s.%s" % (location, self.MIME_TO_EXT[mimetype])
        else:
            path = self.fallback
            mimetype = 'image/png'  # FIXME Hardcoded type.

        response.status_code = 200
        response.mimetype = mimetype
        response.last_modified = \
            datetime.fromtimestamp(os.path.getmtime(path), timezone.utc)\
                    .replace(tzinfo=None, microsecond=0)

        # TODO check for If-Modified-Since and If-None-Match

        response.response = wrap_file(environ, open(path, 'rb'))
        response.direct_passthrough = True

        return response


class RootHandler:

    def __init__(self, location: str):
        self.path = os.path.join(location, "Ranking.html")

    def __call__(self, environ, start_response):
        return self.wsgi_app(environ, start_response)

    @responder
    def wsgi_app(self, environ, start_response):
        request = Request(environ)

        response = Response()
        response.status_code = 200
        response.mimetype = "text/html"
        response.last_modified = \
            datetime.fromtimestamp(os.path.getmtime(self.path), timezone.utc)\
                    .replace(tzinfo=None, microsecond=0)
        response.cache_control.no_cache = True
        # TODO check for If-Modified-Since and If-None-Match
        response.response = wrap_file(environ, open(self.path, 'rb'))
        response.direct_passthrough = True

        return response


class PublicConfigHandler:

    def __init__(self, pub_config: PublicConfig):
        self.pub_config = pub_config

    def __call__(self, environ, start_response):
        return self.wsgi_app(environ, start_response)

    @responder
    def wsgi_app(self, environ, start_response):
        request = Request(environ)

        response = Response()
        response.status_code = 200
        response.mimetype = "application/json"
        print(str(self.pub_config))
        response.data = json.dumps(
            self.pub_config,
            default=lambda o: o.__dict__,
            sort_keys=True,
        )

        return response


class RoutingHandler:

    def __init__(
        self,
        root_handler: RootHandler,
        event_handler: DataWatcher,
        logo_handler: ImageHandler,
        score_handler: ScoreHandler,
        history_handler: HistoryHandler,
        public_config_handler: PublicConfigHandler,
    ):
        self.router = Map([
            Rule("/", methods=["GET"], endpoint="root"),
            Rule("/history", methods=["GET"], endpoint="history"),
            Rule("/scores", methods=["GET"], endpoint="scores"),
            Rule("/events", methods=["GET"], endpoint="events"),
            Rule("/logo", methods=["GET"], endpoint="logo"),
            Rule("/config", methods=["GET"], endpoint="public_config")
        ])

        self.event_handler = event_handler
        self.logo_handler = logo_handler
        self.score_handler = score_handler
        self.history_handler = history_handler
        self.root_handler = root_handler
        self.public_config_handler = public_config_handler

    def __call__(self, environ, start_response):
        return self.wsgi_app(environ, start_response)

    def wsgi_app(self, environ, start_response):
        route = self.router.bind_to_environ(environ)
        try:
            endpoint, args = route.match()
        except HTTPException as exc:
            return exc(environ, start_response)

        if endpoint == "events":
            return self.event_handler(environ, start_response)
        elif endpoint == "logo":
            return self.logo_handler(environ, start_response)
        elif endpoint == "root":
            return self.root_handler(environ, start_response)
        elif endpoint == "scores":
            return self.score_handler(environ, start_response)
        elif endpoint == "history":
            return self.history_handler(environ, start_response)
        elif endpoint == 'public_config':
            return self.public_config_handler(environ, start_response)


class NamespaceDispatcher:
    """Route /<group>/... to a per-group ranking, the rest to the root.

    Each group namespace is a complete, isolated ranking built by
    app_factory over groups_dir/<group>/. Namespaces found on disk are
    loaded at startup; a new one is created by the first authenticated
    write (PUT or DELETE) addressed to it. Paths whose first segment is
    not a valid group name (including reserved ones) go to the root.

    """

    def __init__(
        self,
        root_app,
        groups_dir: str,
        app_factory: Callable[[str], object],
        username: str,
        password: str,
        realm_name: str,
    ):
        self.root_app = root_app
        self.groups_dir = groups_dir
        self.app_factory = app_factory
        self.username = username
        self.password = password
        self.realm_name = realm_name
        self.apps: dict[str, object] = dict()

        os.makedirs(groups_dir, exist_ok=True)
        for name in sorted(os.listdir(groups_dir)):
            path = os.path.join(groups_dir, name)
            if is_valid_group_name(name) and os.path.isdir(path):
                self.apps[name] = self._make_namespace(name)

    def _make_namespace(self, name: str):
        """Build the guarded application of the group namespace name."""
        path = os.path.join(self.groups_dir, name)
        return VisibilityGuard(
            self.app_factory(path), path, name,
            self.username, self.password, self.realm_name)

    def authorized(self, request: Request) -> bool:
        return request.authorization is not None and \
            request.authorization.type == "basic" and \
            request.authorization.username == self.username and \
            request.authorization.password == self.password

    def __call__(self, environ, start_response):
        path: str = environ.get("PATH_INFO", "")
        name, slash, rest = path.lstrip("/").partition("/")
        if not is_valid_group_name(name):
            return self.root_app(environ, start_response)

        app = self.apps.get(name)
        if app is None:
            request = Request(environ)
            if request.method not in ("PUT", "DELETE"):
                return NotFound()(environ, start_response)
            if not self.authorized(request):
                return CustomUnauthorized(self.realm_name)(
                    environ, start_response)
            logger.info("Creating ranking namespace %s.", name)
            app = self._make_namespace(name)
            self.apps[name] = app

        script_name = environ.get("SCRIPT_NAME", "") + "/" + name
        if not slash:
            return redirect(script_name + "/", code=301)(
                environ, start_response)

        environ["SCRIPT_NAME"] = script_name
        environ["PATH_INFO"] = "/" + rest
        return app(environ, start_response)


def build_ranking_app(config: Config, lib_dir: str, web_dir: str):
    """Build the WSGI app serving one ranking stored in lib_dir.

    config: the RWS configuration (credentials, buffer size, public
        settings).
    lib_dir: the directory holding this ranking's data.
    web_dir: the directory with the static frontend files.

    return: the WSGI application.

    """
    os.makedirs(lib_dir, exist_ok=True)

    stores: dict[str, Store] = dict()

    stores["subchange"] = Store(
        Subchange, os.path.join(lib_dir, 'subchanges'), stores)
    stores["submission"] = Store(
        Submission, os.path.join(lib_dir, 'submissions'), stores,
        [stores["subchange"]])
    stores["user"] = Store(
        User, os.path.join(lib_dir, 'users'), stores,
        [stores["submission"]])
    stores["team"] = Store(
        Team, os.path.join(lib_dir, 'teams'), stores,
        [stores["user"]])
    stores["task"] = Store(
        Task, os.path.join(lib_dir, 'tasks'), stores,
        [stores["submission"]])
    stores["contest"] = Store(
        Contest, os.path.join(lib_dir, 'contests'), stores,
        [stores["task"]])

    stores["contest"].load_from_disk()
    stores["task"].load_from_disk()
    stores["team"].load_from_disk()
    stores["user"].load_from_disk()
    stores["submission"].load_from_disk()
    stores["subchange"].load_from_disk()

    seed_flags_and_teams(lib_dir, stores["team"])
    seed_logo(lib_dir)
    seed_faces(lib_dir)

    stores["scoring"] = ScoringStore(stores)
    stores["scoring"].init_store()

    toplevel_handler = RoutingHandler(
        RootHandler(web_dir),
        DataWatcher(stores, config.buffer_size),
        ImageHandler(
            os.path.join(lib_dir, '%(name)s'),
            os.path.join(web_dir, 'img', 'logo.png')),
        ScoreHandler(stores),
        HistoryHandler(stores),
        PublicConfigHandler(config.public))

    # cache_timeout=0: browsers ask for each file again (the ETag makes the
    # answer a 304), so a page never runs the scripts of an older version.
    wsgi_app = SharedDataMiddleware(DispatcherMiddleware(
        toplevel_handler, {
            '/contests': StoreHandler(
                stores["contest"],
                config.username, config.password, config.realm_name),
            '/tasks': StoreHandler(
                stores["task"],
                config.username, config.password, config.realm_name),
            '/teams': StoreHandler(
                stores["team"],
                config.username, config.password, config.realm_name),
            '/users': StoreHandler(
                stores["user"],
                config.username, config.password, config.realm_name),
            '/submissions': StoreHandler(
                stores["submission"],
                config.username, config.password, config.realm_name),
            '/subchanges': StoreHandler(
                stores["subchange"],
                config.username, config.password, config.realm_name),
            '/faces': ImageHandler(
                os.path.join(lib_dir, 'faces', '%(name)s'),
                os.path.join(web_dir, 'img', 'face.png')),
            '/flags': ImageHandler(
                os.path.join(lib_dir, 'flags', '%(name)s'),
                os.path.join(web_dir, 'img', 'flag.png')),
            '/sublist': SubListHandler(stores),
        }), {'/': web_dir}, cache_timeout=0)

    # The visibility guard wakes the event streams through it.
    wsgi_app.event_source = toplevel_handler.event_handler
    return wsgi_app


def main() -> int:
    """Entry point for RWS.

    return: exit code (0 on success, 1 on error)

    """
    parser = argparse.ArgumentParser(
        description="Ranking for CMS.")
    parser.add_argument("--config", type=str,
                        help="override config file")
    parser.add_argument("-d", "--drop", action="store_true",
                        help="drop the data already stored")
    parser.add_argument("-y", "--yes", action="store_true",
                        help="do not require confirmation on dropping data")
    args = parser.parse_args()

    config = load_config(args.config)

    # Keep the static files context manager alive for the application lifetime
    static_files_context = importlib.resources.path("cmsranking", "static")
    web_dir = str(static_files_context.__enter__())
    # Register cleanup handler to properly exit the context manager
    atexit.register(static_files_context.__exit__, None, None, None)

    if args.drop:
        if args.yes:
            ans = 'y'
        else:
            ans = input("Are you sure you want to delete directory %s? [y/N] " %
                        config.lib_dir).strip().lower()
        if ans in ['y', 'yes']:
            print("Removing directory %s." % config.lib_dir)
            shutil.rmtree(config.lib_dir)
        else:
            print("Not removing directory %s." % config.lib_dir)
        return 0

    def make_app(lib_dir: str):
        return build_ranking_app(config, lib_dir, web_dir)

    wsgi_app = NamespaceDispatcher(
        make_app(config.lib_dir), os.path.join(config.lib_dir, "groups"),
        make_app, config.username, config.password, config.realm_name)

    servers: list[WSGIServer] = list()
    if config.http_port is not None:
        http_server = WSGIServer(
            (config.bind_address, config.http_port), wsgi_app)
        servers.append(http_server)
        logger.info(f"Listening to HTTP requests at {config.bind_address}:{config.http_port}")
    if config.https_port is not None:
        https_server = WSGIServer(
            (config.bind_address, config.https_port), wsgi_app,
            certfile=config.https_certfile, keyfile=config.https_keyfile)
        servers.append(https_server)
        logger.info(f"Listening to HTTPS requests at {config.bind_address}:{config.https_port}")

    def sigterm_handler(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, sigterm_handler)

    try:
        gevent.joinall(list(gevent.spawn(s.serve_forever) for s in servers))
    except KeyboardInterrupt:
        pass
    finally:
        gevent.joinall(list(gevent.spawn(s.stop) for s in servers))
    return 0
