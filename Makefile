.PHONY: build-go run-go test-go

build-go:
	go build -o bin/liv-factory ./cmd/liv-factory

run-go:
	go run ./cmd/liv-factory $(ARGS)

test-go:
	go test ./cmd/liv-factory
