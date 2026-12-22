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
            <strong>Ideas deserve better than a blank canvas.</strong>
          </p>
          <p>
            PosterAI is an AI-powered creative platform that turns ideas into
            compelling promotional designs. It brings together natural-language
            understanding, visual intelligence, and generative AI to simplify
            the process of creating professional posters.
          </p>
          <p>
            At its core is <strong>PosterPilot</strong>, an AI creative agent
            designed to understand what users want to communicate and translate
            those ideas into visual concepts. Users can describe their
            requirements in natural language or voice, upload reference images
            to guide the visual direction, choose from multiple poster formats,
            and generate artwork tailored to their needs.
          </p>
          <p>
            Behind the experience, PosterAI combines multiple AI capabilities
            into an intelligent generation workflow. It analyses reference-image
            aesthetics when provided, transforms creative instructions into
            detailed image-generation prompts, and guides the image-generation
            process to produce the final artwork. Business information and
            branding can also be incorporated into the creation process, helping
            users create promotional content that reflects their business
            identity.
          </p>
          <p>
            From product advertisements and business promotions to special
            offers and social-media creatives, PosterAI aims to make
            high-quality visual content creation faster, more accessible, and
            less dependent on professional design skills.
          </p>
          <p>
            <strong>
              PosterAI is more than an image generator. It is an AI-driven
              creative workflow that turns human ideas into visual
              communication.
            </strong>
          </p>
        </div>
        <div>
          <h2>Meet the Creator</h2>
          <p>
            <strong>
              Building intelligent solutions through AI and engineering.
            </strong>
          </p>
          <p>
            I'm Mohan Kannan, a Computer Science graduate focused on Artificial
            Intelligence, Machine Learning, and Generative AI. I enjoy building
            practical AI applications and turning complex technologies into
            useful real-world solutions.
          </p>
          <p>
            My expertise spans Python, Machine Learning, Deep Learning, FastAPI,
            and Generative AI technologies, including LLMs, RAG, LangChain,
            LangGraph, LoRA fine-tuning, and agentic AI workflows.
          </p>
          <p>
            Feel free to explore my work and technical projects on{" "}
            <strong>GitHub</strong> or connect with me on{" "}
            <strong>LinkedIn</strong>. I'm always open to meaningful
            collaborations, innovative ideas, and opportunities to build
            impactful AI solutions.
          </p>
          <p>
            <strong>
              For collaboration or professional enquiries, feel free to get in
              touch.
            </strong>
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
              Email
              <Mail size={16} />
            </a>
          </div>
        </div>
      </div>
    </main>
  );
}
