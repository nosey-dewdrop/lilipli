//! Optional CPU experiment, one unsewn panel, no collision objects.
//! Local coordinates in SI units with positive Y up.
use nedo_cpu::{ClothMaterial, ClothModel, ContactFreeCloth, NedoModel, StepSettings};
use serde::Deserialize;
use std::io::{self, Read};

#[derive(Deserialize)]
struct Batch {
    rest: Vec<[f32; 3]>,
    faces: Vec<[usize; 3]>,
    positions: Vec<[f32; 3]>,
    velocities: Vec<[f32; 3]>,
    pinned: Vec<bool>,
    density: f32,
    stretch: f32,
    bend: f32,
    damping: f32,
    ticks: usize,
    compact: bool,
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let b: Batch = serde_json::from_reader(io::stdin().lock().take(6_000_000))?;
    if !(3..=1500).contains(&b.rest.len())
        || b.faces.len() > 3000
        || !(1..=8).contains(&b.ticks)
        || !(0.03..=0.9).contains(&b.density)
        || !(1.0..=100.0).contains(&b.stretch)
        || !(0.0..=100.0).contains(&b.bend)
        || !b.damping.is_finite()
        || !(0.0..=50.0).contains(&b.damping)
    {
        return Err("unsupported panel".into());
    }
    // Preserve default stiffness at the workshop default. No calibrated
    // conversion exists between constraint relaxation and elastic moduli.
    let m = ClothMaterial::default();
    let model = ClothModel::new(
        &b.rest,
        &b.faces,
        ClothMaterial {
            density: b.density,
            tri_ke: m.tri_ke * b.stretch / 85.,
            tri_ka: m.tri_ka * b.stretch / 85.,
            edge_ke: m.edge_ke * b.bend / 22.,
        },
    )?;
    let mut cloth = ContactFreeCloth::new(model, b.positions, b.velocities, b.pinned)?;
    let network = if b.compact {
        NedoModel::Compact
    } else {
        NedoModel::Full
    }
    .load()?;
    let cfg = StepSettings {
        dt: 1. / 240.,
        damping_rate: b.damping,
        ..StepSettings::default()
    };
    let mut residual = 0.;
    for _ in 0..b.ticks {
        residual = cloth.step(&network, cfg)?.residual_rms;
    }
    serde_json::to_writer(
        io::stdout().lock(),
        &(cloth.positions(), cloth.velocities(), residual),
    )?;
    Ok(())
}
