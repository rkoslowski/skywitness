import "@fontsource-variable/besley/wght.css";
import "@fontsource/b612/400.css";
import "@fontsource/b612/700.css";
import "./styles.css";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { live } from "./api";
import { History } from "./History";

createRoot(document.getElementById("root")!).render(live && location.pathname === "/history" ? <History /> : <App />);
