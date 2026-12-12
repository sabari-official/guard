import { Component, type ErrorInfo, type ReactNode } from "react";

interface ErrorBoundaryProps {
  children: ReactNode;
}

interface ErrorBoundaryState {
  hasError: boolean;
  message: string;
}

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  override state: ErrorBoundaryState = {
    hasError: false,
    message: "",
  };

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return {
      hasError: true,
      message: error.message || "Unexpected rendering error.",
    };
  }

  override componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error("UI ErrorBoundary caught error:", error.message, info.componentStack);
  }

  override render(): ReactNode {
    if (this.state.hasError) {
      return (
        <main className="app-shell">
          <div className="error-banner" role="alert">
            <h2>Something went wrong in the Guardian UI</h2>
            <p>{this.state.message}</p>
          </div>
        </main>
      );
    }
    return this.props.children;
  }
}
