export async function apiRequest<T = any>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    headers: {
      ...(options?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(options?.headers || {}),
    },
    ...options,
  });
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      msg = data.detail || data.error || JSON.stringify(data);
    } catch {
      msg = await res.text();
    }
    throw new Error(msg);
  }
  return res.json();
}

export async function uploadStudioFile(file: File | Blob, category = "general", filename?: string): Promise<{ filename: string; file_path: string; size_bytes: number }> {
  const fd = new FormData();
  const fname = filename || (file instanceof File ? file.name : "recording.webm");
  fd.append("file", file, fname);
  const res = await fetch(`/api/uploads?category=${encodeURIComponent(category)}`, {
    method: "POST",
    body: fd,
  });
  if (!res.ok) {
    const err = await res.text();
    throw new Error(err || `Upload failed (${res.status})`);
  }
  return res.json();
}

export function fileStreamUrl(filePath: string): string {
  return `/api/files?path=${encodeURIComponent(filePath)}`;
}
