import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import App from "./App";
import { initInstallPrompt } from "./pwa";
import "./index.css";

initInstallPrompt();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
