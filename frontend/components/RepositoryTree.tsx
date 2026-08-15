"use client";

import { useState } from "react";

import type {
  FileTreeNode,
} from "../services/api";


interface RepositoryTreeProps {
  nodes: FileTreeNode[];
}


interface TreeNodeProps {
  node: FileTreeNode;
  level: number;
}


function TreeNode({
  node,
  level,
}: TreeNodeProps) {

  const [expanded, setExpanded] =
    useState(level < 1);


  const isDirectory =
    node.type === "directory";


  const handleClick = () => {

    if (isDirectory) {
      setExpanded((value) => !value);
    }
  };


  return (
    <div>
      <button
        type="button"
        onClick={handleClick}
        className="file-tree-item w-full text-left"
        style={{
          paddingLeft: `${level * 20 + 12}px`,
          border: 'none',
          background: 'transparent',
          width: '100%',
        }}
      >
        <span className="file-icon">
          {isDirectory ? (expanded ? "📂" : "📁") : "📄"}
        </span>

        <span className="file-path">
          {node.name}
        </span>

        {isDirectory && (
          <span style={{ marginLeft: 'auto', fontSize: '10px', opacity: 0.5 }}>
            {expanded ? "−" : "+"}
          </span>
        )}
      </button>


      {isDirectory && expanded && (
        <div>
          {node.children.map((child) => (
            <TreeNode
              key={child.path}
              node={child}
              level={level + 1}
            />
          ))}
        </div>
      )}

    </div>
  );
}


export default function RepositoryTree({
  nodes,
}: RepositoryTreeProps) {

  if (!nodes.length) {

    return (
      <p className="text-sm text-gray-500">
        No repository files found.
      </p>
    );
  }


  return (
    <div style={{ padding: '8px 0' }}>
      {nodes.map((node) => (
        <TreeNode
          key={node.path}
          node={node}
          level={0}
        />
      ))}
    </div>
  );
}