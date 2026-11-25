import { Component, type ErrorInfo, type ReactNode } from "react";
import { AlertTriangle, RotateCcw } from "lucide-react";

interface Props {
  children: ReactNode;
  /** Zone concernée, affichée dans le message (« cette section » par défaut). */
  label?: string;
}

/** Une erreur de rendu reste confinée à la zone au lieu de vider toute la page (page blanche). */
export class ErrorBoundary extends Component<Props, { error: Error | null }> {
  state = { error: null as Error | null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("Erreur d'affichage", error, info.componentStack);
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div role="alert" className="card flex flex-col items-start gap-3 p-5 text-sm">
        <p className="flex items-center gap-2 font-semibold text-red-700">
          <AlertTriangle size={18} />
          Impossible d'afficher {this.props.label ?? "cette section"}.
        </p>
        <p className="text-slate-600">{this.state.error.message}</p>
        <button type="button" className="btn-secondary" onClick={() => this.setState({ error: null })}>
          <RotateCcw size={15} />
          Réessayer
        </button>
      </div>
    );
  }
}
