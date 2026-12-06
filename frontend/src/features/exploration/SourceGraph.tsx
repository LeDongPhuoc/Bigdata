import { useQuery } from "@tanstack/react-query";
import { Background, Controls, ReactFlow, type Node } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import "./exploration.css";
import { api } from "../../lib/api";
import { ErrorState, Loading } from "../../components/ui";

type Graph = {
  nodes: { id: string; label: string; kind: string }[];
  edges: { id: string; source: string; target: string }[];
  truncated: boolean;
  node_limit: number;
};
const labels: Record<string, string> = {
  job: "Nội dung tuyển dụng",
  skill: "Kỹ năng được nhắc",
  industry: "Ngành nghề",
  location: "Địa điểm nguồn",
  company_label: "Nhãn công ty chưa xác minh",
};

export function SourceGraph({ id, version }: { id: string; version: string }) {
  const graph = useQuery({
    queryKey: ["tinix", "graph", version, id],
    queryFn: ({ signal }) =>
      api<Graph>(`/tinix/jobs/${id}/graph?version=${version}`, { signal }),
  });
  if (graph.isPending)
    return <Loading label="Đang đọc quan hệ trong ArangoDB…" />;
  if (graph.isError)
    return (
      <ErrorState error={graph.error} retry={() => void graph.refetch()} />
    );
  const counts: Record<string, number> = {};
  const columns: Record<string, number> = {
    job: 0,
    skill: 1,
    industry: 2,
    location: 3,
    company_label: 4,
  };
  const nodes: Node[] = graph.data.nodes.map((node) => {
    const row = counts[node.kind] || 0;
    counts[node.kind] = row + 1;
    return {
      id: node.id,
      data: { label: `${labels[node.kind]}: ${node.label}` },
      position: { x: columns[node.kind] * 290, y: row * 130 },
      className: `explore-node ${node.kind === "job" ? "job-root" : node.kind === "skill" ? "skill-node" : "location-node"}`,
    };
  });
  return (
    <section
      className="source-graph-section"
      aria-label="Quan hệ từ dữ liệu chuẩn hóa"
    >
      <h3>Quan hệ trong dữ liệu tuyển dụng</h3>
      <p>
        Cạnh đọc trực tiếp từ ArangoDB sau bước dựng graph của Spark. Kỹ năng là
        nhãn được nhắc trong văn bản; nhãn công ty không xác minh pháp nhân. Đây
        không phải mạng lưới nhân viên hay giới thiệu.
      </p>
      <div className="explore-graph" aria-label="Đồ thị dữ liệu tuyển dụng">
        <ReactFlow
          key={`${version}:${id}`}
          defaultNodes={nodes}
          defaultEdges={graph.data.edges.map((edge) => ({
            ...edge,
            type: "smoothstep",
          }))}
          fitView
          nodesConnectable={false}
          minZoom={0.1}
          maxZoom={1.5}
        >
          <Background />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>
      <p>
        {graph.data.nodes.length} đỉnh; {graph.data.edges.length} cạnh.{" "}
        {graph.data.truncated
          ? `Đã giới hạn tối đa ${graph.data.node_limit} đỉnh; không phải toàn graph.`
          : "Hiển thị các quan hệ trực tiếp của nội dung được chọn."}
      </p>
      <details>
        <summary>Đọc danh sách quan hệ</summary>
        <ul className="source-relations">
          {graph.data.nodes
            .filter((n) => n.kind !== "job")
            .map((node) => (
              <li key={node.id}>
                <strong>{labels[node.kind]}:</strong> {node.label}
              </li>
            ))}
        </ul>
      </details>
    </section>
  );
}
