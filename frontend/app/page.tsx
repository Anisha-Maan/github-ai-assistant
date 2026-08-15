import RepositoryForm from "../components/RepositoryForm";


export default function HomePage() {

  return (
    <main className="home-page">

      <div className="container">

        <section className="hero">

          <div className="hero-badge">
            AI-powered developer tool
          </div>


          <h1>
            Understand any
            <br />
            <span className="gradient-text">GitHub repository</span>
          </h1>


          <p className="hero-description">
            Paste a GitHub repository URL and get
            an instant overview of its structure,
            technologies, and codebase.
          </p>


          <RepositoryForm />


          <div className="hero-hint">

            <span>✓</span>
            Public GitHub repositories supported

          </div>

        </section>


        <section className="features">

          <div className="feature-card glass-card interactive">

            <div className="feature-icon">
              01
            </div>

            <h3>
              Repository Analysis
            </h3>

            <p>
              Automatically retrieve repository
              metadata and understand the project.
            </p>

          </div>


          <div className="feature-card glass-card interactive">

            <div className="feature-icon">
              02
            </div>

            <h3>
              File Structure
            </h3>

            <p>
              Explore the complete structure of
              files and directories.
            </p>

          </div>


          <div className="feature-card glass-card interactive">

            <div className="feature-icon">
              03
            </div>

            <h3>
              AI Understanding
            </h3>

            <p>
              Ask questions about the repository
              and get intelligent answers.
            </p>

          </div>

        </section>

      </div>

    </main>
  );
}