import { createRoot } from "react-dom/client";

const root = document.getElementById("root");
if (!root) {
  throw new Error("Missing React root");
}

createRoot(root).render(<main><h1>{document.title}</h1></main>);
