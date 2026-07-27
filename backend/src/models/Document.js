import mongoose from "mongoose";

const documentSchema = new mongoose.Schema(
  {
    userId: { type: mongoose.Schema.Types.ObjectId, ref: "User", required: true },
    folderId: { type: String, required: true },
    filename: { type: String, required: true },
    domain: {
      type: String,
      enum: ["legal", "medical", "academic", "general"],
      required: true,
    },
    summary: { type: String, default: "" },
    chunksCreated: { type: Number, default: 0 },
    fileUrl: { type: String, default: "" }, // where the original file is served from, for PDF page-jump links
    status: {
      type: String,
      enum: ["processing", "ready", "failed"],
      default: "processing",
    },
  },
  { timestamps: true }
);

export default mongoose.model("Document", documentSchema);