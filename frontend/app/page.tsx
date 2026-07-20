"use client";

import { useState } from "react";

export default function Home() {
  const [repositoryUrl, setRepositoryUrl] = useState("");
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);

  const handleAnalyze = async () => {
    const url = repositoryUrl.trim();

    if (!url) {
      setMessage("Please enter a GitHub repository URL.");
      return;
    }

    if (!url.startsWith("https://github.com/")) {
      setMessage("Please enter a valid GitHub URL.");
      return;
    }

    setLoading(true);
    setMessage("");

    // Temporary simulation
    await new Promise((resolve) =>
      setTimeout(resolve, 1500)
    );

    setMessage(
      `Repository received:\n${url}`
    );

    setLoading(false);
  };


  return (
    <main className="min-h-screen bg-gray-100 flex items-center justify-center px-4">

      <div className="bg-white shadow-xl rounded-xl p-8 w-full max-w-xl">

        <h1 className="text-3xl font-bold text-center mb-4">
          AI GitHub Repository Assistant
        </h1>


        <p className="text-gray-600 text-center mb-8">
          Analyze any public GitHub repository using AI.
        </p>


        <input
          type="text"
          placeholder="https://github.com/facebook/react"
          value={repositoryUrl}
          onChange={(e) =>
            setRepositoryUrl(e.target.value)
          }
          className="w-full border rounded-lg p-3 mb-4"
        />


        <button
          onClick={handleAnalyze}
          disabled={loading}
          className="w-full bg-black text-white rounded-lg p-3 hover:bg-gray-800"
        >
          {loading ? "Analyzing..." : "Analyze Repository"}
        </button>


        <div className="mt-6">

          <h2 className="font-semibold">
            Current URL:
          </h2>

          <p className="text-gray-600 break-all">
            {repositoryUrl || "Nothing entered"}
          </p>

        </div>


        {message && (
          <div className="mt-6 bg-gray-100 p-4 rounded-lg whitespace-pre-line">
            {message}
          </div>
        )}

      </div>

    </main>
  );
}