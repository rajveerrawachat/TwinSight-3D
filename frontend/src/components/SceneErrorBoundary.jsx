import { Component } from "react";

export default class SceneErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, message: "" };
  }

  static getDerivedStateFromError(error) {
    return {
      hasError: true,
      message: error?.message || "WebGL rendering error",
    };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="scene-fallback" role="alert">
          <strong>3D Rack Viewport Unavailable</strong>
          <span>{this.state.message}</span>
          <span>Live telemetry charts and controls remain active.</span>
        </div>
      );
    }
    return this.props.children;
  }
}
