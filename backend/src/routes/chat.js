import express from "express";
import fetch from "node-fetch";
import ChatSession from "../models/ChatSession.js";

const router = express.Router();

// POST /api/chat/ask
// Body: { folderId, domain, question, userId }
router.post("/ask", async (req, res) => {
  try {
    const { folderId, domain, question, userId } = req.body;
    if (!folderId || !domain || !question) {
      return res.status(400).json({ error: "folderId, domain, and question are required" });
    }

    let session = await ChatSession.findOne({ folderId, userId });
    if (!session) {
      session = await ChatSession.create({
        userId: userId || "000000000000000000000000",
        folderId,
        domain,
        messages: [],
      });
    }

    const chatHistory = session.messages.slice(-10).map((m) => ({
      role: m.role,
      content: m.content,
    }));

    const mlResponse = await fetch(`${process.env.ML_SERVICE_URL}/query/ask`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        collection_id: folderId,
        domain,
        question,
        chat_history: chatHistory,
      }),
    });

    if (!mlResponse.ok) {
      const errText = await mlResponse.text();
      return res.status(502).json({ error: "ml-service query failed", detail: errText });
    }

    const result = await mlResponse.json();

    session.messages.push({ role: "user", content: question });
    session.messages.push({
      role: "assistant",
      content: result.answer,
      sources: result.sources,
    });
    await session.save();

    res.json(result);
  } catch (err) {
    console.error(err);
    res.status(500).json({ error: "Internal server error" });
  }
});

// GET /api/chat/:folderId
router.get("/:folderId", async (req, res) => {
  const session = await ChatSession.findOne({ folderId: req.params.folderId });
  res.json(session?.messages || []);
});

export default router;
