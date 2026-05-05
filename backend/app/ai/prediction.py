from app.services import predict_eoy_rate

MODEL_DESCRIPTION = "Prototype EOY prediction model using trend, gap velocity, and inverse-measure handling."

__all__ = ["MODEL_DESCRIPTION", "predict_eoy_rate"]
