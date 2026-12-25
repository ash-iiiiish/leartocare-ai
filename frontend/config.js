// The backend serves this page, so "/api" is enough. A separate dev server on port 5500
// talks to port 8000. Set apiBase yourself if you deploy them apart.
window.APP_CONFIG = {
  apiBase: location.port === "5500" ? `http://${location.hostname}:8000/api` : "/api",
  speechLang: "en-IN", // recognition language
  voiceLang: "en-GB", // preferred voice for Margaret
};
