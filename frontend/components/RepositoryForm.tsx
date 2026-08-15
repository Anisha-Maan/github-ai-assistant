"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";


export default function RepositoryForm() {

  const router = useRouter();

  const [
    repositoryUrl,
    setRepositoryUrl,
  ] = useState("");


  const [
    loading,
    setLoading,
  ] = useState(false);


  const [
    error,
    setError,
  ] = useState("");


  async function handleSubmit(
    event: FormEvent<HTMLFormElement>
  ) {

    event.preventDefault();

    setError("");


    const url =
      repositoryUrl.trim();


    if (!url) {

      setError(
        "Please enter a GitHub repository URL."
      );

      return;
    }


    try {

      const parsed =
        new URL(url);


      if (
        parsed.hostname !==
        "github.com"
      ) {

        throw new Error(
          "Please enter a valid GitHub repository URL."
        );
      }


      const parts =
        parsed.pathname
          .split("/")
          .filter(Boolean);


      if (parts.length < 2) {

        throw new Error(
          "Please enter a complete repository URL."
        );
      }


      setLoading(true);


      sessionStorage.setItem(
        "repositoryUrl",
        url
      );


      router.push("/analyze");

    } catch (err) {

      setError(
        err instanceof Error
          ? err.message
          : "Invalid repository URL."
      );

    } finally {

      setLoading(false);
    }
  }


  return (
    <form
      onSubmit={handleSubmit}
      className="repository-form"
    >
      <div className="input-wrapper">
        <input
          type="url"
          value={repositoryUrl}
          onChange={(event) => setRepositoryUrl(event.target.value)}
          placeholder="https://github.com/owner/repository"
          disabled={loading}
        />
        <button
          type="submit"
          className="btn-primary"
          disabled={loading}
        >
          {loading ? "Opening..." : "Analyze Repository"}
        </button>
      </div>

      {error && (
        <p className="form-error">
          {error}
        </p>
      )}
    </form>
  );
}