/** Renders authenticated WhatsApp media without putting session tokens in URLs. */
import { useEffect, useState } from "react";
import { FileText, Download } from "lucide-react";
import { api } from "../lib/api";

type Props = {
  mediaId: number;
  mediaType: string | null | undefined;
};

export function MediaBubble({ mediaId, mediaType }: Props) {
  const [url, setUrl] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    let objectUrl: string | null = null;
    setUrl(null);
    setFailed(false);

    api.get(`/api/media/${mediaId}`)
      .then(async (res) => {
        if (!res.ok) throw new Error("Media unavailable");
        const blob = await res.blob();
        if (!active) return;
        objectUrl = URL.createObjectURL(blob);
        setUrl(objectUrl);
      })
      .catch(() => {
        if (active) setFailed(true);
      });

    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [mediaId]);

  if (failed) return <span className="mt-1 block text-xs text-gray-500">Attachment unavailable.</span>;
  if (!url) return <span className="mt-1 block text-xs text-gray-500" role="status">Loading attachment…</span>;

  if (mediaType === "image") {
    return (
      <a href={url} target="_blank" rel="noopener noreferrer" className="block mt-1">
        <img src={url} alt="Message attachment" className="max-h-48 rounded-lg border border-white/10 object-cover" />
      </a>
    );
  }
  if (mediaType === "video") {
    return (
      <video controls className="mt-1 max-h-48 rounded-lg border border-white/10">
        <source src={url} />
        Your browser does not support video playback.
      </video>
    );
  }
  if (mediaType === "audio") {
    return (
      <audio controls className="mt-1 w-full h-9">
        <source src={url} />
        Your browser does not support audio playback.
      </audio>
    );
  }
  return (
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer"
      download
      className="mt-1 flex items-center gap-2 text-xs text-brand-400 hover:text-brand-300 underline w-fit"
    >
      <FileText size={14} /> Download attachment <Download size={12} />
    </a>
  );
}
