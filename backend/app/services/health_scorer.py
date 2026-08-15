from typing import Any
from app.models.repository import RepositoryHealth, HealthCategoryBreakdown

def calculate_health_score(tree: list[dict[str, Any]], readme: str | None) -> RepositoryHealth:
    score = 0
    issues = []
    recommendations = []
    
    # Categories
    doc_score = 0
    org_score = 0
    test_score = 0
    dep_score = 0
    cicd_score = 0

    # 1. Documentation (20 points max)
    if readme:
        doc_score += 10
        if len(readme) > 500:
            doc_score += 10
        else:
            issues.append("README is very short.")
            recommendations.append("Expand README to include setup and usage instructions.")
    else:
        issues.append("Missing README.")
        recommendations.append("Add a comprehensive README.md.")
    
    score += doc_score

    # Scan tree for structures
    has_src = False
    has_gitignore = False
    has_tests = False
    has_deps = False
    has_ci = False
    has_docker = False
    
    for item in tree:
        path = item.get("path", "").lower()
        if not path:
            continue
            
        parts = path.split("/")
        filename = parts[-1]
        
        # Org
        if filename in {"src", "app", "lib"}:
            has_src = True
        if filename == ".gitignore":
            has_gitignore = True
            
        # Tests
        if "test" in path or "tests" in path or "spec" in path:
            has_tests = True
            
        # Dependencies
        if filename in {"package.json", "requirements.txt", "pyproject.toml", "go.mod", "pom.xml", "build.gradle"}:
            has_deps = True
            
        # CI/CD
        if ".github/workflows" in path or ".gitlab-ci.yml" in path or ".travis.yml" in path:
            has_ci = True
        
        # Docker
        if filename == "dockerfile" or filename == "docker-compose.yml":
            has_docker = True
            
    # 2. Organization (30 points max)
    if has_src:
        org_score += 15
    else:
        issues.append("No common source directory (src/, app/, etc.) found.")
        recommendations.append("Consider organizing source code into a dedicated directory.")
        
    if has_gitignore:
        org_score += 15
    else:
        issues.append("Missing .gitignore file.")
        recommendations.append("Add a .gitignore file to prevent tracking unnecessary files.")
        
    score += org_score
    
    # 3. Testing (20 points max)
    if has_tests:
        test_score += 20
    else:
        issues.append("No automated tests detected.")
        recommendations.append("Add unit or integration tests to improve code reliability.")
        
    score += test_score
    
    # 4. Dependencies (10 points max)
    if has_deps:
        dep_score += 10
    else:
        issues.append("No package manager file found.")
        recommendations.append("Use a dependency manager (e.g. package.json, requirements.txt) to track dependencies.")
        
    score += dep_score
    
    # 5. CI/CD (20 points max)
    if has_ci:
        cicd_score += 10
    else:
        issues.append("No CI/CD pipeline detected.")
        recommendations.append("Add GitHub Actions or another CI tool for automated testing.")
        
    if has_docker:
        cicd_score += 10
    else:
        issues.append("No Dockerfile or container configuration found.")
        recommendations.append("Add a Dockerfile to containerize the application.")
        
    score += cicd_score
    
    # Grade Calculation
    if score >= 90:
        grade = "A+"
    elif score >= 80:
        grade = "A"
    elif score >= 70:
        grade = "B"
    elif score >= 60:
        grade = "C"
    elif score >= 50:
        grade = "D"
    else:
        grade = "F"
        
    return RepositoryHealth(
        score=score,
        grade=grade,
        categories=HealthCategoryBreakdown(
            documentation=doc_score,
            organization=org_score,
            testing=test_score,
            dependencies=dep_score,
            ci_cd=cicd_score
        ),
        issues=issues,
        recommendations=recommendations
    )
