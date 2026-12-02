"""Interactive Knowledge Graph engine built with NetworkX and PyVis."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import networkx as nx
from pyvis.network import Network
from sqlalchemy import select
from sqlalchemy.orm import Session

from config import STATUS_COLORS, THEME_COLORS
from database.models import Entity, Memory, Relationship, Source


EDGE_COLORS = {
    "SUPERSEDES": "#F59E0B",
    "MODIFIES": "#A855F7",
    "COEXISTS_WITH": "#10B981",
    "CONTEXT_VARIANT": "#06B6D4",
    "CONTRADICTS": "#EF4444",
    "CORROBORATES": "#3B82F6",
    "BELONGS_TO": "#475569",
    "SOURCED_FROM": "#334155",
}


class MemoryGraphBuilder:
    """Constructs NetworkX graphs and interactive dark-theme PyVis HTML visualizations."""

    @staticmethod
    def build_networkx_graph(
        session: Session,
        include_sources: bool = True,
        include_rejected: bool = True,
        entity_filter: Optional[str] = None,
        context_filter: Optional[str] = None,
    ) -> nx.MultiDiGraph:
        """Build a NetworkX MultiDiGraph from entities, memories, sources, and relationships."""
        graph = nx.MultiDiGraph()

        stmt = select(Memory)
        if not include_rejected:
            stmt = stmt.where(Memory.status != "REJECTED")
        if entity_filter and entity_filter != "All":
            stmt = stmt.where(Memory.entity_name == entity_filter)
        if context_filter and context_filter != "All":
            stmt = stmt.where(Memory.context == context_filter)

        memories = list(session.scalars(stmt).all())
        memory_ids = {m.id for m in memories}

        # Add Entity nodes
        entities_seen = set()
        for mem in memories:
            ent_node_id = f"entity_{mem.entity_id}"
            if ent_node_id not in entities_seen:
                entities_seen.add(ent_node_id)
                ent: Optional[Entity] = mem.entity
                graph.add_node(
                    ent_node_id,
                    node_type="entity",
                    label=mem.entity_name,
                    title=(
                        f"Entity: {mem.entity_name}\n"
                        f"Type: {ent.entity_type if ent else 'general'}"
                    ),
                    color=THEME_COLORS["accent_indigo"],
                    shape="diamond",
                    size=26,
                )

            # Add Memory node
            mem_node_id = f"mem_{mem.id}"
            status_color = STATUS_COLORS.get(mem.status, "#10B981")
            short_val = mem.value if len(mem.value) <= 22 else f"{mem.value[:19]}..."
            graph.add_node(
                mem_node_id,
                node_type="memory",
                memory_id=mem.id,
                status=mem.status,
                context=mem.context,
                label=f"#{mem.id}: {mem.attribute}={short_val}",
                title=(
                    f"Memory #{mem.id} [{mem.status}]\n"
                    f"Entity: {mem.entity_name}\n"
                    f"Attribute: {mem.attribute}\n"
                    f"Value: {mem.value}\n"
                    f"Context: {mem.context}\n"
                    f"Confidence: {mem.confidence:.2f} | Reliability: {mem.reliability:.2f}\n"
                    f"Source: {mem.source.name if mem.source else 'Unknown'}\n"
                    f"Claim: {mem.raw_content}"
                ),
                color=status_color,
                shape="dot",
                size=16 + int(mem.confidence * 10),
            )

            graph.add_edge(
                mem_node_id,
                ent_node_id,
                label="ABOUT",
                relationship_type="BELONGS_TO",
                color=EDGE_COLORS["BELONGS_TO"],
                dashes=False,
            )

            if include_sources and mem.source:
                src: Source = mem.source
                src_node_id = f"src_{src.id}"
                if not graph.has_node(src_node_id):
                    graph.add_node(
                        src_node_id,
                        node_type="source",
                        label=f"Src: {src.name}",
                        title=(
                            f"Source: {src.name}\n"
                            f"Type: {src.source_type}\n"
                            f"Reliability: {src.dynamic_reliability:.2f}\n"
                            f"Verified: {src.is_verified}"
                        ),
                        color="#0EA5E9" if src.is_verified else "#F59E0B",
                        shape="triangle",
                        size=18,
                    )
                graph.add_edge(
                    mem_node_id,
                    src_node_id,
                    label="FROM",
                    relationship_type="SOURCED_FROM",
                    color=EDGE_COLORS["SOURCED_FROM"],
                    dashes=True,
                )

        # Add Memory-to-Memory Relationship edges
        relationships = session.scalars(select(Relationship)).all()
        for rel in relationships:
            if rel.source_memory_id in memory_ids and rel.target_memory_id in memory_ids:
                src_id = f"mem_{rel.source_memory_id}"
                tgt_id = f"mem_{rel.target_memory_id}"
                graph.add_edge(
                    src_id,
                    tgt_id,
                    label=rel.relationship_type,
                    relationship_type=rel.relationship_type,
                    title=rel.explanation or rel.relationship_type,
                    color=EDGE_COLORS.get(rel.relationship_type, "#94A3B8"),
                    dashes=(rel.relationship_type in {"COEXISTS_WITH", "CONTEXT_VARIANT"}),
                    width=2.5,
                )

        return graph

    @staticmethod
    def compute_graph_metrics(graph: nx.MultiDiGraph) -> Dict[str, Any]:
        """Compute structural analytics from the NetworkX memory graph."""
        num_nodes = graph.number_of_nodes()
        num_edges = graph.number_of_edges()
        entity_nodes = [n for n, d in graph.nodes(data=True) if d.get("node_type") == "entity"]
        memory_nodes = [n for n, d in graph.nodes(data=True) if d.get("node_type") == "memory"]
        source_nodes = [n for n, d in graph.nodes(data=True) if d.get("node_type") == "source"]

        undirected = graph.to_undirected()
        components = nx.number_connected_components(undirected) if num_nodes > 0 else 0

        top_entities: List[Dict[str, Any]] = []
        for enode in entity_nodes:
            deg = graph.degree(enode)
            top_entities.append(
                {
                    "entity": graph.nodes[enode].get("label", enode),
                    "connections": deg,
                }
            )
        top_entities.sort(key=lambda x: -x["connections"])

        contradiction_edges = sum(
            1
            for _, _, d in graph.edges(data=True)
            if d.get("relationship_type") == "CONTRADICTS"
        )

        return {
            "total_nodes": num_nodes,
            "total_edges": num_edges,
            "entity_count": len(entity_nodes),
            "memory_count": len(memory_nodes),
            "source_count": len(source_nodes),
            "connected_components": components,
            "contradiction_edges": contradiction_edges,
            "top_entities": top_entities[:5],
        }

    @classmethod
    def render_pyvis_html(
        cls,
        graph: nx.MultiDiGraph,
        height: str = "600px",
    ) -> str:
        """Render the NetworkX graph into an interactive dark-theme PyVis HTML string."""
        net = Network(
            height=height,
            width="100%",
            directed=True,
            bgcolor="#0B0F19",
            font_color="#F3F4F6",
            cdn_resources="in_line",
        )
        net.barnes_hut(
            gravity=-4500,
            central_gravity=0.35,
            spring_length=140,
            spring_strength=0.04,
            damping=0.09,
        )

        for node_id, data in graph.nodes(data=True):
            net.add_node(
                node_id,
                label=data.get("label", str(node_id)),
                title=data.get("title", ""),
                color=data.get("color", "#06B6D4"),
                shape=data.get("shape", "dot"),
                size=data.get("size", 18),
                borderWidth=2,
            )

        for u, v, data in graph.edges(data=True):
            net.add_edge(
                u,
                v,
                label=data.get("label", ""),
                title=data.get("title", data.get("label", "")),
                color=data.get("color", "#64748B"),
                dashes=data.get("dashes", False),
                width=data.get("width", 1.5),
                arrows="to",
            )

        net.set_options(
            """
            {
              "nodes": {
                "font": {"size": 13, "face": "Inter, Segoe UI, sans-serif", "color": "#F3F4F6"}
              },
              "edges": {
                "font": {"size": 10, "align": "middle", "color": "#CBD5E1", "strokeWidth": 0},
                "smooth": {"type": "dynamic"}
              },
              "interaction": {
                "hover": true,
                "navigationButtons": true,
                "keyboard": true,
                "tooltipDelay": 120
              }
            }
            """
        )
        return net.generate_html()
