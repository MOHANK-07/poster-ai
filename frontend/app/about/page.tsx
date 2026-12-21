"use client";
import { useEffect, useState } from "react";
import { ArrowUpRight, Mail } from "lucide-react";
import WorkspaceHeader from "../components/workspace-header";
import { request } from "../[step]/api";
const email = "mohank.exec@gmail.com";
export default function About() {
  const [user, setUser] = useState("");
  useEffect(() => {
    request("me")
      .then((x) => setUser(x.username))
      .catch(() => setUser(""));
  }, []);
  return (
    <main className="workspace">
      <WorkspaceHeader active="about" user={user} />
      <div className="wrap body narrow stack about">
        <div>
          <h1>
            Meet <span>PosterAI</span>
          </h1>
          <p>
            PosterAI is an AI-powered poster creation platform designed to
            transform simple ideas into professional visual content. Users can
            describe their creative requirements in natural language, provide
            visual references and select the formats they need. The platform
            brings these inputs together to create promotional and advertising
            posters through an intelligent, automated workflow.
          </p>
          <p>
            At the heart of PosterAI is PosterPilot, an AI creative agent that
            interprets user instructions, studies reference-image aesthetics
            when provided, and develops detailed visual prompts for image
            generation. By combining language understanding, visual analysis and
            image-generation technology, PosterAI aims to make professional
            poster creation more accessible, efficient and intuitive.
          </p>
        </div>
        <div>
          <h2>About the Creator</h2>
          <p>
            PosterAI is created by Mohan, a Computer Science graduate interested
            in Artificial Intelligence, Machine Learning and Generative AI. His
            work focuses on building practical AI applications, exploring
            agentic workflows and turning emerging AI technologies into useful
            products.
          </p>
        </div>
        <div>
          <h2>Connect</h2>
          <div className="tools">
            <a
              href="https://www.linkedin.com/in/mohan-k-b41145414/"
              target="_blank"
              rel="noreferrer"
            >
              LinkedIn
              <ArrowUpRight size={16} />
            </a>
            <a
              href="https://github.com/MOHANK-07"
              target="_blank"
              rel="noreferrer"
            >
              GitHub
              <ArrowUpRight size={16} />
            </a>
            <a href={"mailto:" + email}>
              <Mail size={16} />
              Email
            </a>
          </div>
        </div>
      </div>
    </main>
  );
}
