import { API_URL } from "@/lib/api";

export async function DELETE(
  _req: Request,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  if (!/^\d+$/.test(id)) {
    return Response.json({ detail: "ID tài liệu không hợp lệ" }, { status: 400 });
  }
  try {
    return await fetch(`${API_URL}/documents/${id}`, { method: "DELETE" });
  } catch {
    return Response.json({ detail: "Không kết nối được với API" }, { status: 502 });
  }
}
