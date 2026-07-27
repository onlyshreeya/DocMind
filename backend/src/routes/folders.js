import express from "express";
import Folder from "../models/Folder.js";
import Document from "../models/Document.js";
import ChatSession from "../models/ChatSession.js";

const router = express.Router();

const STUB_USER_ID = "000000000000000000000000"; // TODO: replace once auth exists

// GET /api/folders — list all folders for the user
router.get("/", async (req, res) => {
  const folders = await Folder.find({ userId: STUB_USER_ID }).sort({ createdAt: -1 });
  res.json(folders);
});

// POST /api/folders — create a new folder with a fixed domain
router.post("/", async (req, res) => {
  try {
    const { name, domain } = req.body;
    if (!name || !domain) {
      return res.status(400).json({ error: "name and domain are required" });
    }
    const folder = await Folder.create({ userId: STUB_USER_ID, name, domain });
    res.status(201).json(folder);
  } catch (err) {
    console.error(err);
    res.status(500).json({ error: "Internal server error" });
  }
});

// DELETE /api/folders/:id — remove a folder and everything inside it
router.delete("/:id", async (req, res) => {
  try {
    const folder = await Folder.findById(req.params.id);
    if (!folder) return res.status(404).json({ error: "Folder not found" });

    await Document.deleteMany({ folderId: req.params.id });
    await ChatSession.deleteMany({ folderId: req.params.id });
    await folder.deleteOne();
    // TODO: also drop the corresponding ChromaDB collection in ml-service

    res.status(204).send();
  } catch (err) {
    console.error(err);
    res.status(500).json({ error: "Internal server error" });
  }
});

export default router;
