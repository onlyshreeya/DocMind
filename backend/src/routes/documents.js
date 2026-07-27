import express from "express";
import multer from "multer";
import fs from "fs";
import path from "path";
import { fileURLToPath } from "url";
import FormData from "form-data";
import fetch from "node-fetch";
import Document from "../models/Document.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const UPLOADS_ROOT = path.join(__dirname, "..", "..", "uploads");

const router = express.Router();
const upload = multer({ storage: multer.memoryStorage() });

function safeFilename(name) {
  // strip path separators and odd characters, keep it simple and predictable
  return name.replace(/[/\\]/g, "_");
}

// POST /api/documents/upload
router.post("/upload", upload.single("file"), async (req, res) => {
  try {
    const { domain, folderId, userId } = req.body;
    if (!req.file || !domain || !folderId) {
      return res.status(400).json({ error: "file, domain, and folderId are required" });
    }

    const doc = await Document.create({
      userId: userId || "000000000000000000000000",
      folderId,
      filename: req.file.originalname,
      domain,
      status: "processing",
    });

    // Persist the original file to disk so it can be linked to (e.g. PDF page jumps)
    const folderDir = path.join(UPLOADS_ROOT, folderId);
    fs.mkdirSync(folderDir, { recursive: true });
    const diskName = `${doc._id}_${safeFilename(req.file.originalname)}`;
    fs.writeFileSync(path.join(folderDir, diskName), req.file.buffer);
    doc.fileUrl = `/files/${folderId}/${diskName}`;

    const form = new FormData();
    form.append("collection_id", folderId);
    form.append("domain", domain);
    form.append("file", req.file.buffer, req.file.originalname);

    const mlResponse = await fetch(`${process.env.ML_SERVICE_URL}/ingest/upload`, {
      method: "POST",
      body: form,
      headers: form.getHeaders(),
    });

    if (!mlResponse.ok) {
      const errText = await mlResponse.text();
      doc.status = "failed";
      await doc.save();
      return res.status(502).json({ error: "ml-service ingest failed", detail: errText });
    }

    const mlData = await mlResponse.json();
    doc.status = "ready";
    doc.chunksCreated = mlData.chunks_created;
    doc.summary = mlData.preview || "";
    await doc.save();

    res.status(201).json(doc);
  } catch (err) {
    console.error(err);
    res.status(500).json({ error: "Internal server error" });
  }
});

// GET /api/documents/:folderId
router.get("/:folderId", async (req, res) => {
  const docs = await Document.find({ folderId: req.params.folderId }).sort({ createdAt: -1 });
  res.json(docs);
});

// DELETE /api/documents/:id
router.delete("/:id", async (req, res) => {
  const doc = await Document.findById(req.params.id);
  if (doc?.fileUrl) {
    const diskPath = path.join(UPLOADS_ROOT, doc.fileUrl.replace("/files/", ""));
    fs.unlink(diskPath, () => {}); // best-effort cleanup, don't fail the request if this errors
  }
  await Document.findByIdAndDelete(req.params.id);
  // TODO: also delete the corresponding vectors from the ml-service collection
  res.status(204).send();
});

export default router;