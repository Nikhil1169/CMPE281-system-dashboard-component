// Address field of the home data sheet: suggestions while typing, keyboard pick, nothing found.
import { describe, expect, it, vi } from "vitest";
import * as React from "react";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AddressSearch, type GeoAddress } from "@/components/AddressSearch";
import { mockApi, renderPage, signIn } from "./pageHarness";

const STORY: GeoAddress = { label: "500 Story Road, San Jose, CA 95116", addressLine: "500 Story Road", city: "San Jose", state: "CA", zip: "95116", lat: 37.329, lng: -121.859, exact: false };

function Harness({ onPick }: { onPick: (a: GeoAddress) => void }) {
  const [v, setV] = React.useState("");
  return <AddressSearch id="addr" value={v} onChange={setV} onPick={(a) => { setV(a.addressLine); onPick(a); }} />;
}

describe("AddressSearch", () => {
  it("suggests addresses after three letters and picks one with the keyboard", async () => {
    signIn("staff");
    const api = mockApi({ "GET /geo/search": { items: [STORY], source: "osm" } });
    const onPick = vi.fn();
    renderPage(<Harness onPick={onPick} />);
    const box = screen.getByRole("combobox");
    await userEvent.type(box, "500 Story");
    expect(await screen.findByRole("option", { name: /500 Story Road/ })).toBeInTheDocument();
    expect(api.calls.at(-1)!.query.get("q")).toBe("500 Story");
    await userEvent.keyboard("{Enter}");
    expect(onPick).toHaveBeenCalledWith(STORY);
    expect(box).toHaveValue("500 Story Road");
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });

  it("says so when nothing matches, and does not look up two letters", async () => {
    signIn("staff");
    const api = mockApi({ "GET /geo/search": { items: [], source: "osm" } });
    renderPage(<Harness onPick={vi.fn()} />);
    await userEvent.type(screen.getByRole("combobox"), "zz");
    await new Promise((r) => setTimeout(r, 400));
    expect(api.calls).toHaveLength(0);
    await userEvent.type(screen.getByRole("combobox"), "q");
    expect(await screen.findByText(/No match/)).toBeInTheDocument();
  });
});
