# GPU worker

Not implemented. The prototype runs all models on the local Mac at no cost.

A cloud worker would run `dub.service.PipelineService` in a CUDA container and exchange job folders with the API through object storage. The current synthesis, transcription and translation engines use MLX, which needs Apple hardware, so a worker needs CUDA versions of those three engines behind the same interfaces.

Creating or running a cloud worker costs money and needs the PM's approval first.
