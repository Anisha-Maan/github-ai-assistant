import Link from "next/link";


export default function Header() {

  return (
    <header className="site-header">

      <div className="container header-inner">

        <Link
          href="/"
          className="logo"
        >

          <span className="logo-icon">
            AI
          </span>

          <span>
            GitHub Assistant
          </span>

        </Link>


        <nav className="navigation">

          <Link href="/">
            Home
          </Link>

          <a
            href="https://github.com"
            target="_blank"
            rel="noopener noreferrer"
          >
            GitHub
          </a>

        </nav>

      </div>

    </header>
  );
}