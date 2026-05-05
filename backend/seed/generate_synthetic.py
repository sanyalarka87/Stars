from app.data import get_store


def main() -> None:
    store = get_store()
    print("Synthetic PERFORM+ Star Analytics dataset")
    for key in ["contracts", "plans", "domains", "measures", "providers", "members", "rates", "gaps", "goals"]:
        print(f"{key}: {len(store[key]):,}")


if __name__ == "__main__":
    main()
