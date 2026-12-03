var SOCKETIO_ORIGIN = (SOCKETIO_URL && SOCKETIO_URL !== '/') ? SOCKETIO_URL : window.location.origin;
var SOCKET = io(SOCKETIO_ORIGIN, {
    'transports': ['polling'],
    'upgrade': false,
    'withCredentials': true,
    'sync disconnect on unload': false,
});

/*
 * Small compatibility facade used by the existing GUI code, which was written
 * for Socket.IO 0.9 (SOCKET.socket.connected/sessionid/connect()).
 */
SOCKET.socket = {
    get connected() {
        return SOCKET.connected;
    },
    get connecting() {
        return !SOCKET.connected && !SOCKET.disconnected;
    },
    get sessionid() {
        return SOCKET.id || '';
    },
    connect: function() {
        SOCKET.connect();
    },
};

function _socketio_args(payload) {
    return Array.isArray(payload) ? payload : [payload];
}

SOCKET.on("message", function(payload) {
  message_callback.apply(null, _socketio_args(payload));
});

SOCKET.on("task_status", function(payload) {
  task_status_callback.apply(null, _socketio_args(payload));
});

SOCKET.on("task_event", function(payload) {
  task_event_callback.apply(null, _socketio_args(payload));
});

SOCKET.on("info", function(payload) {
  info_callback.apply(null, _socketio_args(payload));
});

SOCKET.on("error", function(payload) {
  error_callback.apply(null, _socketio_args(payload));
});

SOCKET.on("connect", function(e) {
  connect_callback(e);
  SOCKET.emit('subscribe');
});

SOCKET.on("disconnect", function(e) {
  disconnect_callback(e);
});

SOCKET.on("connect_error", function(e) {
  console.log("Socket.io connection error", e);
  if (typeof error_callback === 'function') {
    error_callback('', '');
  }
});

SOCKET.on("unsubscribe", function(e) {
  console.log("Unsubscribe");
});

function esio(action, view, args, kwargs) {
  if (!SOCKET.socket.connected) {
    alert2(gettext('Socket.io disconnected. Cannot execute task.'));
    return false;
  }

  var method = {
    'get'   : 'GET',
    'create': 'POST',
    'set'   : 'PUT',
    'delete': 'DELETE',
    'GET'   : 'GET',
    'POST'  : 'POST',
    'PUT'   : 'PUT',
    'DELETE': 'DELETE',
  };

  var _view = view.split('_');
  var module = _view[0];

  if (typeof(args) === 'undefined') {
    args = [];
  }

  if (typeof(kwargs) === 'undefined') {
    kwargs = {};
  }

  return SOCKET.emit(module, method[action], view, args, kwargs);
}

function get_siosid() {
  return SOCKET.socket.sessionid || '';
}
