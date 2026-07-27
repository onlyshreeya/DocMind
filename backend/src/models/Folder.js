import mongoose from "mongoose";

const folderSchema = new mongoose.Schema(
  {
    userId: { type: mongoose.Schema.Types.ObjectId, ref: "User", required: true },
    name: { type: String, required: true, trim: true },
    domain: {
      type: String,
      enum: ["legal", "medical", "academic", "general"],
      required: true,
    },
  },
  { timestamps: true }
);

export default mongoose.model("Folder", folderSchema);
