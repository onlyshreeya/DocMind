import express from "express";
import cors from "cors";
import dotenv from "dotenv";
import path from "path";
import { fileURLToPath } from "url";
import { connectDB } from "./config/db.js";
import folderRoutes from "./routes/folders.js";
import documentRoutes from "./routes/documents.js";
import chatRoutes from "./routes/chat.js";

dotenv.config();

const __dirname = path.dirname(fileURLToPath(import.meta.url));

const app = express();
app.use(cors());
app.use(express.json());

// Serves uploaded originals so the frontend can deep-link to a PDF page
app.use("/files", express.static(path.join(__dirname, "..", "uploads")));

app.get("/health", (req, res) => res.json({ status: "ok" }));

app.use("/api/folders", folderRoutes);
app.use("/api/documents", documentRoutes);
app.use("/api/chat", chatRoutes);

const PORT = process.env.PORT || 5000;

connectDB().then(() => {
  app.listen(PORT, () => console.log(`DocMind backend running on port ${PORT}`));
});